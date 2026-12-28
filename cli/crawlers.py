import json
import errno
import os
import time
import logging
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cli.data_import import cmd_export_raw
from db.connection import AdvisoryLockBusy, advisory_lock, get_conn
from db.moderation import normalize_phone
from db.raw_listings import insert_raw_result, update_raw_listing_payload
from db.schema import init_schema
from services.crawl_workflow import crawl_workflow, timed_stage, mark_partial, record_publication

def _get_crawlers(source_filter=None):
    from crawler.guland_pw import GulandCrawler

    all_crawlers = {
        "guland":     GulandCrawler,
    }
    if source_filter:
        cls = all_crawlers.get(source_filter)
        if not cls:
            print(f"Nguồn không hỗ trợ: {source_filter}. Chọn: {list(all_crawlers)}")
            return []
        return [cls()]
    return [cls() for cls in all_crawlers.values()]


def _clean_broker_images_after_download(source=None, limit=None):
    from cleansing.image_cleanup import clean_broker_images
    stats = clean_broker_images(source=source, apply=True, limit=limit, strong=True)
    print(
        f"Clean broker images: scanned={stats.get('scanned', 0)} | "
        f"deleted={stats.get('deleted', 0)} | reasons={stats.get('reasons', {})}"
    )
    _prune_local_s3_images_after_cleanup()
    return stats


def _prune_local_s3_images_after_cleanup():
    from services.image_assets import DATA_IMAGES_DIR
    from services.s3_image_storage import s3_image_storage_enabled
    from services.s3_local_retention import prune_verified_local_images

    if not s3_image_storage_enabled():
        return None
    try:
        stats = prune_verified_local_images(DATA_IMAGES_DIR, apply=True)
    except Exception as exc:
        print(f"[s3-local-prune] failed: {exc}")
        return None
    print(
        f"[s3-local-prune] deleted={stats.get('deleted_files', 0)} | "
        f"bytes={stats.get('deleted_bytes', 0)} | "
        f"missing={stats.get('missing_remote_files', 0)} | "
        f"failures={stats.get('delete_failures', 0)}"
    )
    return stats


@timed_stage("dashboard_prewarm")
def _prewarm_dashboard_cache():
    base_url = (os.getenv("RADAR_DASHBOARD_PREWARM_URL") or "http://127.0.0.1:5000").rstrip("/")
    urls = [f"{base_url}/api/dashboard?cache_refresh=1"]
    urls.extend([f"{base_url}/api/dashboard"] * 3)
    ok = 0
    for url in urls:
        try:
            with urllib.request.urlopen(url, timeout=12) as res:
                if 200 <= getattr(res, "status", 200) < 300:
                    ok += 1
        except Exception as exc:
            print(f"[dashboard-cache] prewarm skipped: {exc}")
            return
    print(f"[dashboard-cache] prewarmed {ok}/{len(urls)} request(s)")


def _refresh_existing_facebook_images(url: str, raw_data: dict):
    """Refresh changed source fields for an already-seen Facebook post."""
    if not url or not raw_data:
        return None

    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, raw_json FROM raw_listings WHERE source='facebook' AND url=?",
            (url,),
        ).fetchone()
        if not row:
            return None

        try:
            existing = json.loads(row["raw_json"] or "{}")
        except Exception:
            existing = {}

        imgs = raw_data.get("imgs") or raw_data.get("img_urls") or []
        old_imgs = existing.get("imgs") or existing.get("img_urls") or []
        incoming = dict(raw_data)
        if old_imgs and not imgs:
            incoming.pop("imgs", None)
            incoming.pop("img_urls", None)
        existing.update(incoming)
        changed = update_raw_listing_payload(
            int(row["id"]),
            existing,
            change_kind="facebook_image_refresh",
            conn=conn,
        )
        return int(row["id"]) if changed else None


def _record_facebook_profile_runs(run_id, report, new_by_profile=None, *, failed=False):
    """Record attempted profiles, including successful runs that import zero posts."""
    from db.crawl_runs import mark_url_done, mark_url_error
    from services.admin_quality import normalize_facebook_profile_url

    completed = set(report.get("completed_profile_urls") or [])
    unattempted = set(report.get("unattempted_profile_urls") or [])
    for raw_url in dict.fromkeys([*(report.get("attempted_profile_urls") or []), *sorted(unattempted)]):
        url = normalize_facebook_profile_url(raw_url)
        if not url:
            continue
        try:
            if raw_url in unattempted:
                mark_url_error(run_id, url, "Không đủ quota Apify; profile chưa được crawl.")
            elif not failed and raw_url in completed:
                mark_url_done(run_id, url, (new_by_profile or {}).get(url, 0))
            else:
                mark_url_error(run_id, url, "Lần crawl không hoàn tất; kiểm tra trạng thái nguồn.")
        except Exception as exc:
            logging.getLogger(__name__).warning("Facebook profile run history unavailable: %s", type(exc).__name__)


def _facebook_crawl_to_raw(
    mode: str,
    limit_override=None,
    profiles=None,
    area_filter=None,
    max_age_days=None,
    progress_callback=None,
    scheduled_only=False,
):
    from crawler.facebook_apify import FacebookApifyCrawler, load_profiles, profiles_due_on
    from crawler.facebook_chrome import build_record, is_relevant
    from config.area_profiles import post_mentions_other_city
    from db.crawl_runs import finish_crawl_run, start_crawl_run
    from services.admin_quality import normalize_facebook_profile_url

    if profiles is None:
        profiles = load_profiles(area_filter=area_filter)
    if not profiles:
        print("[facebook] Khong co profile nao. Kiem tra data/facebook_profiles.json hoac --area")
        return None
    if scheduled_only:
        profiles = profiles_due_on(profiles)
        if not profiles:
            print("[facebook] Khong co profile den lich hom nay.")
            return {
                "fetched": 0, "inserted": 0, "skipped": 0,
                "irrelevant": 0, "out_of_area": 0, "range_filtered": 0,
                "refreshed_images": 0, "inserted_raw_ids": [],
                "refreshed_raw_ids": [],
                "scheduled_skipped": True,
            }

    if scheduled_only:
        from crawler.apify_token_pool import refresh_free_cycles
        renewed = refresh_free_cycles()
        if renewed:
            print(f"[facebook] Renewed {renewed} free Apify account(s) after provider cycle rollover.")
    run_id = start_crawl_run("facebook", area_filter or "all")

    try:
        crawler = FacebookApifyCrawler()
    except RuntimeError as e:
        print(f"[facebook] LOI: {e}")
        finish_crawl_run(run_id, {}, status="error", error_msg=str(e))
        return None

    try:
        if hasattr(crawler, "quota_preflight"):
            budget = crawler.quota_preflight(profiles, mode, limit_override)
            if budget and budget["uncovered_profiles"]:
                from alerts.ops import send_ops_alert
                message = (
                    f"Facebook quota preflight: cần tối đa {budget['required_posts']} bài; "
                    f"quota cục bộ có thể không đủ cho {budget['uncovered_profiles']} profile. "
                    "Vẫn crawl các profile còn quota; kiểm tra Admin > Facebook Crawl."
                )
                print(f"[facebook-quota] {message}")
                try:
                    print(f"[ops-alert] quota warning, sent={send_ops_alert(message)}")
                except Exception as exc:
                    logging.getLogger(__name__).warning("Quota alert failed: %s", type(exc).__name__)
        raw_posts = crawler.crawl_all(profiles, mode=mode, limit_override=limit_override or None)
    except Exception as e:
        _record_facebook_profile_runs(run_id, getattr(crawler, "last_run_report", {}) or {}, failed=True)
        finish_crawl_run(run_id, {}, status="error", error_msg=str(e))
        raise

    crawl_report = getattr(crawler, "last_run_report", {}) or {}
    crawl_partial = bool(crawl_report.get("partial"))
    crawl_messages = [
        str(message).strip()[:240]
        for message in (crawl_report.get("messages") or [])
        if str(message).strip()
    ]
    partial_error = "; ".join(crawl_messages)[:500] or None
    if crawl_partial and partial_error is None:
        partial_error = (
            f"{int(crawl_report.get('unattempted_profiles') or 0)} "
            "profile(s) unattempted"
        )

    if not raw_posts:
        _record_facebook_profile_runs(run_id, crawl_report)
        print("[facebook] Khong co bai nao tu Apify (kiem tra profile URL va APIFY_TOKEN).")
        stats = {"fetched": 0, "inserted": 0, "skipped": 0,
                 "irrelevant": 0, "out_of_area": 0, "range_filtered": 0,
                 "errors": 1 if crawl_partial else 0,
                 "crawl_partial": crawl_partial,
                 "crawl_messages": crawl_messages}
        finish_crawl_run(
            run_id,
            {"fetched": 0, "new": 0},
            status="partial" if crawl_partial else "done",
            error_msg=partial_error,
        )
        return stats

    range_filtered = 0
    if max_age_days:
        cutoff = datetime.now(timezone.utc) - timedelta(days=int(max_age_days))
        before = len(raw_posts)
        raw_posts = [post for post in raw_posts if crawler._is_within_24h(post.get("date_raw") or "", cutoff)]
        range_filtered = before - len(raw_posts)
        print(
            f"[facebook] Range filter: {before} -> {len(raw_posts)} bai "
            f"({int(max_age_days)} ngay)"
        )

    inserted = skipped = irrelevant = out_of_area = refreshed_images = 0
    inserted_raw_ids = []
    refreshed_raw_ids = []
    total_posts = len(raw_posts)
    new_by_profile = {}

    def _emit_progress(done: int) -> None:
        if not progress_callback:
            return
        if done != total_posts and done % 10 != 0:
            return
        progress_callback("import_raw", done, total_posts, {
            "inserted": inserted,
            "skipped": skipped,
            "irrelevant": irrelevant,
            "out_of_area": out_of_area,
            "refreshed_images": refreshed_images,
        })

    _emit_progress(0)
    for idx, post in enumerate(raw_posts, start=1):
        text = post.get("text") or ""
        if not is_relevant(text):
            irrelevant += 1
            _emit_progress(idx)
            continue
        # City filter: chỉ skip khi post ghi RÕ TP KHÁC với profile_city.
        profile_city = post.get("default_area") or ""
        if profile_city and post_mentions_other_city(text, profile_city):
            out_of_area += 1
            _emit_progress(idx)
            continue
        apify_raw = post.pop("_apify_raw", None)
        record = build_record(post)
        if not record:
            irrelevant += 1
            _emit_progress(idx)
            continue
        # Giữ broker_name vào record để lưu raw_json
        broker_name = post.get("broker_name")
        if broker_name:
            record["broker_name"] = broker_name
        phone_norm = normalize_phone(record.get("contact_phone"))
        if phone_norm:
            with get_conn() as conn:
                blocked = conn.execute(
                    "SELECT 1 FROM broker_blacklist WHERE active=1 AND phone_norm=?",
                    (phone_norm,),
            ).fetchone()
            if blocked:
                skipped += 1
                _emit_progress(idx)
                continue
        raw_data = dict(record)
        if apify_raw:
            raw_data["_apify_raw"] = apify_raw
        try:
            insert_result = insert_raw_result(
                source="facebook",
                source_id=record.get("post_id") or None,
                url=record["url"],
                raw_data=raw_data,
                crawl_run_id=run_id,
            )
        except Exception as exc:
            _record_facebook_profile_runs(run_id, crawl_report, failed=True)
            finish_crawl_run(run_id, {}, status="error", error_msg=str(exc)[:500])
            raise
        rid = insert_result.raw_id
        if insert_result.status == "inserted":
            inserted += 1
            profile_url = normalize_facebook_profile_url(record.get("profile_url"))
            new_by_profile[profile_url] = new_by_profile.get(profile_url, 0) + 1
        else:
            refreshed_raw_id = _refresh_existing_facebook_images(record["url"], raw_data)
            if refreshed_raw_id:
                refreshed_images += 1
                refreshed_raw_ids.append(refreshed_raw_id)
            else:
                skipped += 1
        if rid:
            inserted_raw_ids.append(rid)
        _emit_progress(idx)

    _record_facebook_profile_runs(run_id, crawl_report, new_by_profile)
    stats = {"fetched": len(raw_posts), "inserted": inserted,
             "skipped": skipped, "irrelevant": irrelevant,
             "inserted_raw_ids": inserted_raw_ids,
             "refreshed_images": refreshed_images,
             "refreshed_raw_ids": refreshed_raw_ids,
             "out_of_area": out_of_area,
             "range_filtered": range_filtered,
             "errors": 1 if crawl_partial else 0,
             "crawl_partial": crawl_partial,
             "crawl_messages": crawl_messages}
    finish_crawl_run(
        run_id,
        {
            "fetched": stats["fetched"],
            "new": inserted + refreshed_images,
            "skipped": skipped + irrelevant + out_of_area + range_filtered,
        },
        status="partial" if crawl_partial else "done",
        error_msg=partial_error,
    )
    return stats

def cmd_crawl_facebook(args):
    with advisory_lock("crawl-facebook"):
        return _cmd_crawl_facebook(args)


def _cmd_crawl_facebook(args):
    init_schema()

    profiles = [{"url": args.profile, "tier": 20, "broker_name": None, "default_area": None}] if getattr(args, "profile", None) else None
    stats = _facebook_crawl_to_raw(
        mode=args.mode,
        limit_override=getattr(args, "limit", None),
        profiles=profiles,
        area_filter=getattr(args, "area", None)
    )
    if stats is None:
        return

    print(
        f"[facebook] crawled={stats['fetched']} | "
        f"bds={stats['fetched']-stats['irrelevant']} | "
        f"imported={stats['inserted']} | skipped={stats['skipped']} (da co) | "
        f"refreshed_img={stats.get('refreshed_images', 0)} | "
        f"irrelevant={stats['irrelevant']} | out_of_area={stats.get('out_of_area', 0)}"
    )

    if (stats["inserted"] > 0 or stats.get("refreshed_images", 0) > 0) and not getattr(args, "no_reprocess", False):
        print("\nChay reprocess...")
        from cleansing.reprocess import run_full_reprocess
        result = run_full_reprocess()
        r = result["listings"]
        v = result["valuation"]
        print(f"Listings : {r['new']} new | {r['updated']} updated")
        print(f"Valuation: {v['total']} valuated | {v['signals']} signals")
        print(f"\nĐang tải ảnh về local...")
        from cleansing.download_images import download_images
        download_images()
        _clean_broker_images_after_download(source="facebook")
    elif stats["inserted"] == 0:
        print("[facebook] Khong co bai moi, bo qua reprocess.")

def cmd_crawl(args, mode: str = "full"):
    with advisory_lock(f"crawl-{mode}"):
        source = getattr(args, "source", None) or ("facebook" if mode == "incremental" else "all")
        with crawl_workflow(source) as workflow:
            result = _cmd_crawl(args, mode=mode)
        if workflow["status"] == "partial":
            raise SystemExit(2)
        return result


def _print_facebook_import_stats(fb_stats: dict) -> None:
    print(
        f"[facebook] crawled={fb_stats['fetched']} | "
        f"imported={fb_stats['inserted']} | skipped={fb_stats['skipped']} | "
        f"refreshed_img={fb_stats.get('refreshed_images', 0)} | "
        f"irrelevant={fb_stats['irrelevant']} | out_of_area={fb_stats.get('out_of_area', 0)}"
    )


def _download_and_clean_crawl_images(source=None, *, cleanup_limit=None, **kwargs):
    from cleansing.download_images import download_images

    try:
        with timed_stage("images"):
            download_images(**kwargs)
    except AdvisoryLockBusy as exc:
        print(f"[download-images] deferred to image backfill: {exc}")
        return
    with timed_stage("image_cleanup"):
        _clean_broker_images_after_download(source=source, limit=cleanup_limit)


def _export_crawl_backup(args):
    try:
        with timed_stage("raw_export"):
            cmd_export_raw(args)
    except OSError as exc:
        if exc.errno != errno.ENOSPC:
            raise
        mark_partial("Raw backup deferred: disk full; previous backup retained. Listing publication already committed.")
        print("[raw-export] disk full; previous backup retained; free disk space and retry export-raw")


def _postprocess_crawl_batch(args, total_new: int, source_filter=None, image_limit: int | None = None) -> bool:
    if total_new <= 0 or getattr(args, "no_reprocess", False):
        return False

    print(f"\nReprocess {total_new} records moi/cap nhat...")
    from cleansing.reprocess import run_full_reprocess
    with timed_stage("reprocess"):
        result = run_full_reprocess()
    r, v = result["listings"], result["valuation"]
    print(f"Listings : {r['new']} new | {r['updated']} updated")
    print(f"Valuation: {v['total']} valuated | {v['signals']} signals | {v['outliers']} outliers")

    print(f"\nĐang tải ảnh về local...")
    processed_ids = result.get("listings", {}).get("processed_ids") or []
    image_args = {}
    if image_limit is not None:
        image_args = {"limit": image_limit, "max_seconds": 180}
        if processed_ids:
            image_args["listing_ids"] = processed_ids
    _download_and_clean_crawl_images(source_filter, cleanup_limit=image_limit, **image_args)
    return True


@timed_stage("vip_notify")
def _push_vip_notifications(no_alert: bool, crawl_start_ts: str) -> None:
    if no_alert:
        return
    try:
        from cli.notify import push_new_listings_to_vip
        push_stats = push_new_listings_to_vip(since=crawl_start_ts)
        print(f"VIP push: {push_stats['matched_users']} users matched | "
              f"{push_stats['telegram_sent']} TG cards | "
              f"{push_stats['email_users']} email batches")
    except Exception as e:
        print(f"[vip-push] error: {e}")
        mark_partial("VIP notification failed")


def _cmd_crawl_daily_facebook_first(args, crawlers, headless: bool, crawl_start_ts: str):
    no_alert = getattr(args, "no_alert", False)
    crawler_exceptions: list[tuple[str, str]] = []
    _ = (crawlers, headless)

    print(f"\n[facebook] Crawling by profile daily_limit (incremental)...")
    with timed_stage("crawl_facebook"):
        fb_stats = _facebook_crawl_to_raw(mode="incremental", scheduled_only=True)
    if fb_stats is None:
        raise RuntimeError("Facebook crawl did not start; check profiles and token configuration")
    if fb_stats.get("crawl_partial"):
        mark_partial("Facebook crawl incomplete; see per-profile crawl progress")
    total_new = fb_stats["inserted"] + fb_stats.get("refreshed_images", 0)
    if total_new:
        record_publication("pending")
    elif fb_stats["fetched"] or fb_stats.get("scheduled_skipped"):
        record_publication("no_changes")
    if not fb_stats.get("scheduled_skipped"):
        _maybe_send_ops_alert(crawl_start_ts, crawler_exceptions)
    _print_facebook_import_stats(fb_stats)
    if total_new > 0 and _postprocess_crawl_batch(
        args,
        total_new,
        source_filter="facebook",
        image_limit=500,
    ):
        _push_vip_notifications(no_alert, crawl_start_ts)

    if total_new == 0:
        print("\nKhong co tin moi. Kiem tra backlog anh can tai...")
        _download_and_clean_crawl_images(cleanup_limit=200, limit=200, max_seconds=180)
        _prewarm_dashboard_cache()
        print(f"\nKhông có tin mới. DB không thay đổi.")
        return

    class _FakeArgs:
        out = None
    _export_crawl_backup(_FakeArgs())

    _prewarm_dashboard_cache()

    print(f"\n{'='*45}")
    print(f"CRAWL INCREMENTAL DONE — {total_new} records mới")
    print(f"{'='*45}")


def _cmd_crawl(args, mode: str = "full"):
    init_schema()

    headless = not getattr(args, "visible", False)
    no_reprocess = getattr(args, "no_reprocess", False)
    no_alert = getattr(args, "no_alert", False)
    source_filter = getattr(args, "source", None)

    # Capture timestamp ngay trước khi crawl để filter "tin mới run này" cho VIP push
    with get_conn() as _c:
        crawl_start_ts = _c.execute("SELECT datetime('now')").fetchone()[0]

    if mode == "incremental" and not source_filter:
        return _cmd_crawl_daily_facebook_first(args, [], headless, crawl_start_ts)

    crawlers = _get_crawlers(source_filter)
    if not crawlers:
        return

    total_new = 0
    targeted_raw_ids: list[int] = []
    crawler_exceptions: list[tuple[str, str]] = []
    for crawler in crawlers:
        try:
            with timed_stage(f"crawl_{crawler.SOURCE_NAME}"):
                stats = crawler.run(mode=mode, headless=headless)
            if stats.get("errors"):
                mark_partial(f"{crawler.SOURCE_NAME} crawl incomplete")
            if crawler.SOURCE_NAME == "guland":
                changed_raw_ids = [
                    *(stats.get("inserted_raw_ids") or []),
                    *(stats.get("refreshed_raw_ids") or []),
                ]
                targeted_raw_ids.extend(changed_raw_ids)
                total_new += len(changed_raw_ids)
                if source_filter == "guland":
                    if changed_raw_ids:
                        record_publication("pending")
                    elif stats.get("fetched"):
                        record_publication("no_changes")
            else:
                total_new += stats.get("new", 0)
            print(f"[{crawler.SOURCE_NAME}] new={stats['new']} skip={stats['skipped']} err={stats['errors']}")
        except Exception as e:
            print(f"[{crawler.SOURCE_NAME}] Lỗi: {e}")
            crawler_exceptions.append((crawler.SOURCE_NAME, str(e)))
            mark_partial(f"{crawler.SOURCE_NAME} crawl failed")

    _maybe_send_ops_alert(crawl_start_ts, crawler_exceptions)

    if mode == "incremental" and not source_filter:
        print(f"\n[facebook] Crawling by profile daily_limit (incremental)...")
        fb_stats = _facebook_crawl_to_raw(mode="incremental")
        if fb_stats:
            print(
                f"[facebook] crawled={fb_stats['fetched']} | "
                f"imported={fb_stats['inserted']} | skipped={fb_stats['skipped']} | "
                f"refreshed_img={fb_stats.get('refreshed_images', 0)} | "
                f"irrelevant={fb_stats['irrelevant']} | out_of_area={fb_stats.get('out_of_area', 0)}"
            )
            total_new += fb_stats["inserted"] + fb_stats.get("refreshed_images", 0)

    if total_new == 0:
        print("\nKhong co tin moi. Kiem tra backlog anh can tai...")
        _download_and_clean_crawl_images(source_filter, cleanup_limit=200, limit=200, max_seconds=180)
        _prewarm_dashboard_cache()
        print(f"\nKhông có tin mới. DB không thay đổi.")
        return

    if not no_reprocess:
        print(f"\nReprocess {total_new} records moi/cap nhat...")
        if source_filter == "guland":
            from cleansing.reprocess import run_targeted_reprocess
            with timed_stage("reprocess"):
                result = run_targeted_reprocess(list(dict.fromkeys(targeted_raw_ids)))
        else:
            from cleansing.reprocess import run_full_reprocess
            with timed_stage("reprocess"):
                result = run_full_reprocess()
        r, v = result["listings"], result["valuation"]
        print(f"Listings : {r['new']} new | {r['updated']} updated")
        print(f"Valuation: {v['total']} valuated | {v['signals']} signals | {v['outliers']} outliers")

        print(f"\nĐang tải ảnh về local...")
        image_limit = 500 if source_filter else 1000
        processed_ids = result.get("listings", {}).get("processed_ids") or []
        _download_and_clean_crawl_images(
            source_filter,
            cleanup_limit=image_limit,
            limit=image_limit,
            listing_ids=processed_ids or None if source_filter else None,
            max_seconds=180,
        )

    class _FakeArgs:
        out = None
    _export_crawl_backup(_FakeArgs())

    if not no_alert:
        try:
            from cli.notify import push_new_listings_to_vip
            push_stats = push_new_listings_to_vip(since=crawl_start_ts)
            print(f"VIP push: {push_stats['matched_users']} users matched | "
                  f"{push_stats['telegram_sent']} TG cards | "
                  f"{push_stats['email_users']} email batches")
        except Exception as e:
            print(f"[vip-push] error: {e}")

    _prewarm_dashboard_cache()

    print(f"\n{'='*45}")
    print(f"CRAWL {mode.upper()} DONE — {total_new} records mới")
    print(f"{'='*45}")


def _maybe_send_ops_alert(crawl_start_ts: str, crawler_exceptions: list) -> None:
    """Inspect crawl_runs since the run started; fire ops alert if unhealthy."""
    try:
        from alerts.ops import send_ops_alert, summarize_crawl_health

        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT source, status, COALESCE(n_fetched,0) AS n_fetched,
                       COALESCE(n_new,0) AS n_new, COALESCE(error_msg,'') AS error_msg
                FROM crawl_runs
                WHERE source NOT LIKE 'reprocess:%'
                  AND NULLIF(started_at, '')::timestamptz >= ?::timestamptz
                ORDER BY started_at
                """,
                (crawl_start_ts,),
            ).fetchall()
        unhealthy, msg = summarize_crawl_health(rows)
        if crawler_exceptions:
            exc_text = "\n".join(f"- {src}: {err[:180]}" for src, err in crawler_exceptions)
            msg = f"{msg}\n\nException(s):\n{exc_text}"
            unhealthy = True
        if unhealthy:
            sent = send_ops_alert(msg)
            print(f"[ops-alert] unhealthy crawl, sent={sent}")
    except Exception as e:
        print(f"[ops-alert] error: {e}")

def _repair_guland(crawler, rows, headless):
    from playwright.sync_api import sync_playwright

    BATCH_JS = """
    async (urls) => {
        const results = await Promise.all(urls.map(async url => {
            try {
                const r = await fetch(url);
                const html = await r.text();
                const doc = new DOMParser().parseFromString(html, 'text/html');
                const getText = sel => doc.querySelector(sel)?.textContent.trim() || '';
                const priceEl = doc.querySelector('.sdb-inf-data.data-color-1.data-size-xl b');
                const infBs   = [...doc.querySelectorAll('.sdb-inf-data.data-size-lg b')];
                const phoneEl = doc.querySelector('[href^="tel:"]');
                const infoRow = getText('.dtl-inf__row');
                const extract = (...keys) => {
                    for (const k of keys) {
                        const m = infoRow.match(new RegExp(k + '[\\\\s\\\\-:]+([^\\\\n]+?)(?=\\\\s{2,}|$)', 'i'));
                        if (m) return m[1].trim();
                    }
                    return '';
                };
                return {
                    url,
                    price_raw:    priceEl?.textContent.trim() || '',
                    area_raw:     infBs[0]?.textContent.trim() || '',
                    pm2_raw:      infBs[1]?.textContent.trim() || '',
                    description:  getText('.dtl-inf__dsr'),
                    address:      getText('.dtl-stl__row, .dtl-adr'),
                    legal_raw:    extract('Pháp lý'),
                    road_type_raw:extract('Loại đường', 'Đường'),
                    contact_phone: phoneEl ? phoneEl.href.replace('tel:','') : '',
                    imgs: [...doc.querySelectorAll('img')]
                                .map(i => i.getAttribute('data-src') || i.getAttribute('src'))
                                .filter(s => s && s.startsWith('http') && !s.includes('logo') && !s.includes('avatar')),
                };
            } catch(e) { return {url, error: e.message}; }
        }));
        return results;
    }
    """

    BATCH_SIZE = 10
    urls = [r[1] for r in rows]
    raw_by_url = {r[1]: (r[0], json.loads(r[2])) for r in rows}

    repaired = 0
    with sync_playwright() as pw:
        browser, ctx = crawler._launch(pw, headless=headless)
        page = ctx.new_page()
        page.goto("https://guland.vn", wait_until="domcontentloaded", timeout=30_000)
        time.sleep(2)

        for i in range(0, len(urls), BATCH_SIZE):
            batch = urls[i:i + BATCH_SIZE]
            try:
                results = page.evaluate(BATCH_JS, batch)
                for res in (results or []):
                    if not res or res.get("error") or not res.get("url"):
                        continue
                    url = res["url"]
                    raw_id, raw_data = raw_by_url[url]
                    changed = False
                    for field in ["price_raw","area_raw","pm2_raw","description",
                                  "address","legal_raw","road_type_raw","contact_phone", "imgs"]:
                        v = res.get(field, "")
                        if v and v not in ("", "—"):
                            raw_data[field] = v
                            changed = True
                    if changed:
                        with get_conn() as conn:
                            persisted = update_raw_listing_payload(
                                int(raw_id),
                                raw_data,
                                change_kind="source_repair",
                                conn=conn,
                            )
                        if persisted:
                            repaired += 1
                            print(f"  [repair] OK: {url[-50:]}")
            except Exception as e:
                print(f"  [repair] Batch error: {e}")
            done = min(i + BATCH_SIZE, len(urls))
            print(f"  [repair] {done}/{len(urls)} processed, {repaired} repaired")
            time.sleep(0.5)

        browser.close()
    print(f"\n[repair] Xong: {repaired}/{len(rows)} records cập nhật data")

def cmd_repair_missing(args):
    source  = args.source
    limit   = args.limit
    headless = not getattr(args, "visible", False)

    with get_conn() as conn:
        rows = conn.execute("""
            SELECT r.id, r.url, r.raw_json
            FROM raw_listings r JOIN listings l ON l.raw_id = r.id
            WHERE r.source = ? AND (l.area_m2 IS NULL OR l.price_ty IS NULL)
            ORDER BY r.id
        """, (source,)).fetchall()

    if not rows:
        print(f"[repair] Không có listing nào thiếu data (source={source})")
        return

    if limit:
        rows = rows[:limit]

    print(f"[repair] {len(rows)} listings cần re-fetch (source={source})")

    if source == "guland":
        from crawler.guland_pw import GulandCrawler
        crawler = GulandCrawler()
        _repair_guland(crawler, rows, headless)
    else:
        print(f"[repair] Source '{source}' chưa hỗ trợ repair")
        return

    print("\n[repair] Chạy reprocess...")
    from cleansing.reprocess import run_full_reprocess
    stats = run_full_reprocess()
    print(f"[repair] Valuation: {stats.get('valuation', {})}")
