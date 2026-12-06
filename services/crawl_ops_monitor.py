"""Read-only checks for the daily crawl, shared by the admin and OPS timer."""

import argparse
from datetime import datetime, time, timedelta, timezone
import json
import logging
import shutil

from config.settings import PROJECT_ROOT
from crawler.facebook_apify import profile_due_on
from db.connection import get_conn
from db.facebook_profiles import read_profile_config
from services.admin_quality import normalize_crawl_every_days, parse_crawl_dt
from services.crawl_workflow import load_workflow_status, workflow_publication


logger = logging.getLogger(__name__)
VIETNAM = timezone(timedelta(hours=7))
DEADLINE = time(13)
MIN_FREE_GIB = 3
SOURCES = {"facebook": "Facebook", "guland": "Guland"}


def _last_expected_day(now):
    return now.date() - timedelta(days=now.time() < DEADLINE)


def summarize_coverage(profiles, latest_success, now):
    now = now.astimezone(VIETNAM)
    today = now.date()
    expected_day = _last_expected_day(now)
    due = completed = overdue = 0
    for profile in profiles:
        success = latest_success.get(profile["url"].lower())
        success_day = success.astimezone(VIETNAM).date() if success else None
        if profile_due_on(profile, today):
            due += 1
            completed += success_day == today
        cadence = normalize_crawl_every_days(profile.get("crawl_every_days"))
        dates = (expected_day - timedelta(days=offset) for offset in range(cadence))
        last_due = next(day for day in dates if profile_due_on(profile, day))
        overdue += success_day is None or success_day < last_due
    return {"due": due, "completed": completed, "overdue": overdue}


def load_coverage(now):
    profiles = [p for p in read_profile_config() if p.get("active", True)]
    oldest_due = _last_expected_day(now) - timedelta(days=6)
    earliest = datetime.combine(oldest_due, time.min, VIETNAM)
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT LOWER(p.target_url) AS url, MAX(p.completed_at::timestamptz) AS last_success
            FROM crawl_runs c JOIN crawl_run_progress p ON p.run_id = c.id
            WHERE c.source = 'facebook' AND p.status = 'done'
              AND p.completed_at IS NOT NULL AND p.completed_at <> ''
              AND p.completed_at::timestamptz >= ?
            GROUP BY LOWER(p.target_url)
            """,
            (earliest,),
        ).fetchall()
    return summarize_coverage(profiles, {row["url"]: row["last_success"] for row in rows}, now)


def check_crawl_health(workflows=None, *, now=None):
    now = (now or datetime.now(VIETNAM)).astimezone(VIETNAM)
    if workflows is None:
        workflows = {source: load_workflow_status(source) for source in SOURCES}
    expected_day = _last_expected_day(now)
    problems = []
    try:
        coverage = load_coverage(now)
    except Exception as exc:
        logger.warning("Crawl coverage check unavailable: %s", type(exc).__name__)
        coverage = None
        problems.append({"code": "crawl_coverage_unavailable", "label": "Chưa đọc được độ phủ crawl Facebook."})
    if coverage and coverage["overdue"]:
        problems.append({
            "code": "crawl_coverage",
            "label": f"Facebook còn {coverage['overdue']} hồ sơ quá lịch. "
                     f"Hôm nay đã crawl {coverage['completed']}/{coverage['due']} hồ sơ đến hạn.",
        })

    publications = {}
    for source, label in SOURCES.items():
        publication = workflow_publication(workflows.get(source)) or {}
        checked_at = parse_crawl_dt(publication.get("checked_at"))
        stale = (
            publication.get("status") not in {"published", "no_changes"}
            or not checked_at
            or checked_at.astimezone(VIETNAM).date() < expected_day
        )
        publications[source] = {**publication, "stale": bool(stale)}
        if stale:
            problems.append({
                "code": f"stale_{source}",
                "label": f"{label} chưa xác nhận phát hành hoặc kiểm tra không có tin mới "
                         f"cho lịch ngày {expected_day:%d/%m} (hạn 13:00).",
            })

    try:
        backup_path = (PROJECT_ROOT / "data" / "raw_backup.json").resolve().parent
        free_gib = shutil.disk_usage(backup_path).free / 2**30
        if free_gib < MIN_FREE_GIB:
            problems.append({
                "code": "crawl_disk_low",
                "label": f"Ổ lưu dữ liệu crawl còn {free_gib:.1f} GiB, dưới ngưỡng {MIN_FREE_GIB} GiB.",
            })
    except OSError as exc:
        logger.warning("Crawl disk check unavailable: %s", type(exc).__name__)
        problems.append({"code": "crawl_disk_unavailable", "label": "Chưa đọc được dung lượng ổ lưu dữ liệu crawl."})

    return {"coverage": coverage, "publication": publications, "problems": problems}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Show the report without sending Telegram.")
    args = parser.parse_args()
    report = check_crawl_health()
    print(json.dumps(report, ensure_ascii=False))
    if args.dry_run or not report["problems"]:
        return 0

    from alerts.ops import send_ops_alert

    lines = [f"• {problem['label']}" for problem in report["problems"]]
    return 0 if send_ops_alert("Kiểm tra crawl hằng ngày\n" + "\n".join(lines)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
