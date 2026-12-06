from datetime import datetime, timedelta, timezone
import sys
from types import SimpleNamespace
from unittest.mock import Mock

from crawler.facebook_apify import profile_due_on
from services import crawl_ops_monitor as monitor
from services import crawl_workflow as workflow


VN = timezone(timedelta(hours=7))
AFTER_DEADLINE = datetime(2026, 12, 6, 13, 5, tzinfo=VN)


def test_coverage_counts_due_today_and_previous_missed_slots():
    today = AFTER_DEADLINE.date()
    profiles = [
        {"url": f"https://www.facebook.com/broker{i}", "crawl_every_days": 3}
        for i in range(30)
    ]
    due = [p for p in profiles if profile_due_on(p, today)]
    missed_yesterday = next(p for p in profiles if profile_due_on(p, today - timedelta(days=1)))
    completed = {due[0]["url"]: AFTER_DEADLINE - timedelta(hours=1)}

    data = monitor.summarize_coverage([*due[:2], missed_yesterday], completed, AFTER_DEADLINE)
    assert data == {"due": 2, "completed": 1, "overdue": 2}

    early = AFTER_DEADLINE.replace(hour=11)
    completed[due[0]["url"]] = early - timedelta(minutes=10)
    completed[due[1]["url"]] = early - timedelta(days=2)
    data = monitor.summarize_coverage([*due[:2], missed_yesterday], completed, early)
    assert data == {"due": 2, "completed": 1, "overdue": 1}


def test_monitor_distinguishes_no_changes_from_missed_publish_and_low_disk(monkeypatch):
    monkeypatch.setattr(monitor, "load_coverage", lambda _now: {"due": 35, "completed": 34, "overdue": 1})
    facebook = {
        "publication_pending": True,
        "publication": {"status": "published", "checked_at": (AFTER_DEADLINE - timedelta(days=1)).isoformat()},
    }
    guland = {"publication": {"status": "no_changes", "checked_at": AFTER_DEADLINE.replace(hour=12).isoformat()}}
    usage = SimpleNamespace(free=2 * 2**30)
    monkeypatch.setattr(monitor.shutil, "disk_usage", lambda _path: usage)

    result = monitor.check_crawl_health({"facebook": facebook, "guland": guland}, now=AFTER_DEADLINE)
    assert [p["code"] for p in result["problems"]] == ["crawl_coverage", "stale_facebook", "crawl_disk_low"]
    assert result["publication"]["guland"]["status"] == "no_changes"
    assert monitor.check_crawl_health(
        {"facebook": facebook, "guland": guland}, now=AFTER_DEADLINE.replace(hour=12),
    )["publication"]["facebook"]["stale"] is False


def test_previous_publication_survives_crawl_failure_and_pending_blocks_no_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow, "STATUS_DIR", tmp_path)
    monkeypatch.setattr(workflow, "_alert", Mock())
    old_state = {
        "source": "facebook", "status": "done", "stage": "finished",
        "finished_at": AFTER_DEADLINE.isoformat(), "timings": [{"stage": "public_publish"}],
    }
    workflow._save(old_state)

    with workflow.crawl_workflow("facebook"):
        assert workflow.load_workflow_status("facebook")["publication"]["status"] == "published"
        workflow.record_publication("pending")
    with workflow.crawl_workflow("facebook"):
        workflow.record_publication("no_changes")
    state = workflow.load_workflow_status("facebook")
    assert state["publication_pending"] is True
    assert state["publication"]["checked_at"] == old_state["finished_at"]
    with workflow.crawl_workflow("facebook"):
        workflow.record_publication("published")
        workflow.mark_partial("raw backup failed")
    state = workflow.load_workflow_status("facebook")
    assert state["status"] == "partial"
    assert state["publication"]["status"] == "published"
    assert state["publication_pending"] is False

    monkeypatch.setenv("INVOCATION_ID", "new-invocation")
    workflow.record_service_result("facebook", "oom-kill")
    assert workflow.load_workflow_status("facebook")["publication"] == state["publication"]


def test_timer_uses_one_ops_message_and_dry_run_does_not_send(monkeypatch):
    from alerts import ops

    sender = Mock(return_value=True)
    monkeypatch.setattr(ops, "send_ops_alert", sender)
    monkeypatch.setattr(monitor, "check_crawl_health", lambda: {
        "problems": [{"label": "Thiếu hồ sơ"}, {"label": "Ổ đĩa còn ít"}],
    })
    monkeypatch.setattr(sys, "argv", ["crawl_ops_monitor", "--dry-run"])
    assert monitor.main() == 0
    sender.assert_not_called()

    monkeypatch.setattr(sys, "argv", ["crawl_ops_monitor"])
    assert monitor.main() == 0
    sender.assert_called_once_with("Kiểm tra crawl hằng ngày\n• Thiếu hồ sơ\n• Ổ đĩa còn ít")
