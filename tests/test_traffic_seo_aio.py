import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config.seo_locations import SEO_LOCATION_PAGES, TDM_LIVE_WARDS


def _json_ld_graph(html):
    scripts = re.findall(
        r'<script type="application/ld\+json">\s*(.*?)\s*</script>',
        html,
        flags=re.DOTALL,
    )
    assert scripts, "expected server-rendered JSON-LD"
    return [item for script in scripts for item in json.loads(script).get("@graph", [])]


def _fake_signals():
    return [
        {
            "id": index,
            "title": f"Tin Hiệp Thành đáng kiểm tra {index}",
            "ward": "Hiệp Thành",
            "price_ty": 2.0 + index / 10,
            "area_m2": 90 + index,
            "actual_ppm2": 20.0 + index,
            "mos_pct": 12.0 + index,
            "prop_type_label": "Đất nền",
            "days_ago": index,
        }
        for index in range(1, 6)
    ]


def _patch_live_snapshot(monkeypatch, radar_app):
    calls = {}

    def fake_summary(*args, **kwargs):
        calls["summary"] = kwargs
        return {
            "stats": {"total": 204, "signals": 36},
            "market": [
                {"type": "land", "label": "Đất nền", "median": 22.5, "n": 120},
                {"type": "house", "label": "Nhà đất", "median": 31.2, "n": 84},
            ],
        }

    def fake_signals(*args, **kwargs):
        calls["signals"] = kwargs
        return {"signals": _fake_signals()}

    monkeypatch.setattr(radar_app, "load_dashboard_summary", fake_summary)
    monkeypatch.setattr(radar_app, "load_signals", fake_signals)
    return calls


def test_priority_ward_page_renders_live_search_and_aio_snapshot(monkeypatch):
    import app as radar_app

    calls = _patch_live_snapshot(monkeypatch, radar_app)
    response = radar_app.app.test_client().get("/binh-duong/phuong-hiep-thanh")
    html = response.get_data(as_text=True)
    queried_on = datetime.now(timezone(timedelta(hours=7))).date()

    assert response.status_code == 200
    assert "<title>Giá nhà đất Hiệp Thành, Thủ Dầu Một trong một tháng gần nhất" in html
    assert "<h1>Giá nhà đất Hiệp Thành, Thủ Dầu Một trong một tháng gần nhất</h1>" in html
    assert f'22,5 tr/m² từ 120 mẫu trong một tháng tính đến {queried_on:%d/%m/%Y}' in html
    assert 'Giá rao trung bình tại Hiệp Thành, Thủ Dầu Một (Bình Dương cũ)' in html
    assert "Thủ Dầu Một – Bình Dương cũ" in html
    assert "204 tin" in html
    assert "36 tín hiệu" in html
    assert "Giá tham khảo trung bình" in html
    assert "22,5" in html and "31,2" in html
    for signal in _fake_signals():
        assert signal["title"] in html
    assert "Nguồn dữ liệu" in html
    assert "pháp lý" in html
    assert "không thay thế" in html
    assert '<div class="price-tag tag-one">2.3 tỷ</div>' not in html
    assert "<span>TDM</span><span>Thuận An</span>" not in html
    assert 'href="/?tab=signals&amp;ward=Hi%E1%BB%87p+Th%C3%A0nh&amp;source=facebook&amp;date_range=1m"' in html
    assert "intent=watchlist" not in html
    latest_report = radar_app._latest_ward_report("hiep-thanh")
    assert latest_report is not None
    assert f'href="{latest_report["path"]}"' in html
    assert "Hơn 1.000 nhà đầu tư" not in html

    assert calls["summary"]["wards"] == ["Hiệp Thành"]
    assert calls["summary"]["tier"] == "guest"
    assert calls["summary"]["sources"] == ["facebook"]
    assert calls["summary"]["date_range"] == "1m"
    assert calls["signals"]["wards"] == ["Hiệp Thành"]
    assert calls["signals"]["limit"] == 5
    assert calls["signals"]["include_total"] is False
    assert calls["signals"]["tier"] == "guest"
    assert calls["signals"]["sources"] == ["facebook"]
    assert calls["signals"]["date_range"] == "1m"

    graph = _json_ld_graph(html)
    web_page = next(item for item in graph if item.get("@type") == "WebPage")
    dataset = next(item for item in graph if item.get("@type") == "Dataset")
    assert web_page["dateModified"]
    assert dataset["dateModified"]
    assert dataset["spatialCoverage"]["name"] == "Hiệp Thành, Thủ Dầu Một – Bình Dương cũ"


def test_priority_ward_page_degrades_without_database(monkeypatch):
    import app as radar_app

    def unavailable(*args, **kwargs):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(radar_app, "load_dashboard_summary", unavailable)
    monkeypatch.setattr(radar_app, "load_signals", unavailable)

    response = radar_app.app.test_client().get("/binh-duong/phuong-hiep-thanh")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Dữ liệu trực tiếp tạm thời chưa khả dụng" in html
    assert "Hơn 1.000 nhà đầu tư" not in html
    assert not any(item.get("@type") == "Dataset" for item in _json_ld_graph(html))


def test_all_thirteen_tdm_pages_have_live_contract():
    for slug, ward in TDM_LIVE_WARDS.items():
        page = SEO_LOCATION_PAGES[f"binh-duong/phuong-{slug}"]
        assert page["live_ward"] == ward
        assert page["ward_slug"] == slug
    assert "tdc" not in TDM_LIVE_WARDS
    assert "kdc-hiep-thanh" not in TDM_LIVE_WARDS


def test_new_live_ward_uses_canonical_ward_and_degrades_without_database(monkeypatch):
    import app as radar_app

    calls = _patch_live_snapshot(monkeypatch, radar_app)
    response = radar_app.app.test_client().get("/binh-duong/phuong-phu-tan")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert calls["summary"]["wards"] == ["Phú Tân"]
    assert calls["signals"]["wards"] == ["Phú Tân"]
    assert 'href="/?tab=signals&amp;ward=Ph%C3%BA+T%C3%A2n&amp;source=facebook&amp;date_range=1m"' in html

    def unavailable(*args, **kwargs):
        raise RuntimeError("offline")

    monkeypatch.setattr(radar_app, "load_dashboard_summary", unavailable)
    monkeypatch.setattr(radar_app, "load_signals", unavailable)
    unavailable_html = radar_app.app.test_client().get("/binh-duong/phuong-phu-tan").get_data(as_text=True)
    assert "Dữ liệu trực tiếp tạm thời chưa khả dụng" in unavailable_html
    assert not any(item.get("@type") == "Dataset" for item in _json_ld_graph(unavailable_html))


def test_natural_thu_dau_mot_ward_paths_redirect_to_canonical_pages():
    import app as radar_app

    client = radar_app.app.test_client()
    for slug in TDM_LIVE_WARDS:
        response = client.get(f"/binh-duong/thu-dau-mot/{slug}")
        assert response.status_code == 301
        assert response.headers["Location"].endswith(f"/binh-duong/phuong-{slug}")

    tracked = client.get(
        "/binh-duong/thu-dau-mot/hiep-thanh"
        "?utm_source=facebook&utm_medium=social"
    )
    assert tracked.headers["Location"].endswith(
        "/binh-duong/phuong-hiep-thanh"
        "?utm_source=facebook&utm_medium=social"
    )
    assert client.get("/binh-duong/thu-dau-mot/khong-ton-tai").status_code == 404


def test_llms_txt_is_stable_and_links_priority_ward_sources():
    import app as radar_app

    response = radar_app.app.test_client().get("/llms.txt")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert response.content_type == "text/plain; charset=utf-8"
    assert "https://radarbds.vn/binh-duong/thu-dau-mot" in body
    for slug in TDM_LIVE_WARDS:
        assert f"https://radarbds.vn/binh-duong/phuong-{slug}" in body
    assert "pháp lý" in body
    assert "không thay thế" in body
    assert "https://radarbds.vn/agent/site.json" in body
    assert "https://radarbds.vn/agent/openapi.json" in body
    assert "chỉ đọc" in body.lower()
    assert "/api/signals" in body
    assert "detail_href" in body
    assert "204 tin" not in body
    assert "36 tín hiệu" not in body
    report_block = body.split("## Báo cáo mới", 1)[1].split("## Bài phân tích ưu tiên", 1)[0]
    article_block = body.split("## Bài phân tích ưu tiên", 1)[1].split("##", 1)[0]
    assert report_block.count("\n-") <= 8
    assert article_block.count("\n-") <= 12
    assert body == radar_app.app.test_client().get("/llms.txt").get_data(as_text=True)


def test_agent_sources_match_public_pages_and_report_segment_counts(monkeypatch):
    import app as radar_app

    keys = ["bao-cao/phu-my-thang-06-2026", "bao-cao/phu-cuong-thang-06-2026"]
    monkeypatch.setattr(radar_app, "_llms_priority_reports", lambda: [radar_app.SEO_PAGES[k] for k in keys])
    client = radar_app.app.test_client()
    body = client.get("/llms.txt").get_data(as_text=True)
    for item in client.get("/agent/site.json").json["public_sources"]:
        assert item["question"] in body and item["url"] in body
    for key, fact in zip(keys, ("Trung vị giá rao đất nền tại Phú Mỹ trong tháng 06/2026 là 22,2 tr/m², tính từ 64 mẫu đất nền đủ giá/m².",
                               "Đất nền tại Phú Cường trong tháng 06/2026 có 6 mẫu đủ giá/m². Chưa đủ mẫu")):
        line = next(line for line in body.splitlines() if line.endswith("/" + key))
        assert fact in line
        assert fact in client.get("/" + key).get_data(as_text=True)
    html = client.get("/").get_data(as_text=True)
    assert 'id="statsLoading">Đang tải số liệu' in html
    assert 'id="statsReady" hidden' in html and 'id="statTotal">0' not in html


def test_sitemap_has_unique_hub_and_only_canonical_priority_ward_urls():
    import app as radar_app

    sitemap = radar_app.app.test_client().get("/sitemap.xml").get_data(as_text=True)
    locations = re.findall(r"<loc>(.*?)</loc>", sitemap)

    assert locations.count("https://radarbds.vn/bao-cao") == 1
    assert len(locations) == len(set(locations))
    for slug in TDM_LIVE_WARDS:
        assert f"https://radarbds.vn/binh-duong/phuong-{slug}" in locations
        assert f"https://radarbds.vn/binh-duong/thu-dau-mot/{slug}" not in locations


def test_tracking_separates_social_utm_and_ai_referrals_without_full_referrer():
    template = Path("templates/seo_landing.html").read_text(encoding="utf-8")

    assert "socialSources" in template
    assert "socialMediums" in template
    assert "if (params.get('utm_source'))" not in template
    assert "ai_referral_visit" in template
    assert "referrer_host" in template
    for source in ("chatgpt.com", "gemini.google.com", "perplexity.ai", "copilot.microsoft.com"):
        assert source in template
    assert "referrer: document.referrer" not in template
    assert "page_referrer" not in template


def test_canonical_page_views_attach_one_acquisition_context_before_send():
    for template_name in ("partials/seo_tracking.html", "seo_landing.html"):
        template = Path("templates", template_name).read_text(encoding="utf-8")
        canonical_call = (
            "sendRadarEvent(viewEvent, Object.assign({}, acquisitionContext))"
            if "const viewEvent" in template
            else "sendRadarEvent(canonicalViewEvent, Object.assign({}, acquisitionContext))"
        )

        assert template.count("const acquisitionContext") == 1
        assert "channel:" in template
        assert "utm_content" in template
        assert "utm_term" in template
        assert "direct_unknown" in template
        assert "ai_referral_visit" in template
        assert canonical_call in template
        assert template.index("const acquisitionContext") < template.index(canonical_call)
        assert "referrer: document.referrer" not in template
        assert "page_referrer" not in template


def test_ai_referral_event_is_accepted_by_tracking_endpoint(monkeypatch):
    import app as radar_app

    captured = {}

    def fake_log_audit(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(radar_app, "log_audit", fake_log_audit)
    response = radar_app.app.test_client().post(
        "/api/track",
        json={
            "action": "ai_referral_visit",
            "context": {
                "ai_source": "chatgpt",
                "referrer_host": "chatgpt.com",
                "path": "/binh-duong/phuong-hiep-thanh",
                "page_slug": "binh-duong/phuong-hiep-thanh",
            },
        },
    )

    assert response.status_code == 200
    assert response.get_json() == {"ok": True}
    assert captured["action"] == "ai_referral_visit"
    assert captured["context"]["referrer_host"] == "chatgpt.com"


def test_live_snapshot_uses_same_projection_count_as_public_feed(monkeypatch):
    import app as radar_app
    calls = _patch_live_snapshot(monkeypatch, radar_app)
    monkeypatch.setenv("RADAR_SIGNAL_READ_MODEL_ENABLED", "1")
    monkeypatch.setenv("RADAR_LISTING_READ_MODEL_ENABLED", "1")
    monkeypatch.setattr(radar_app, "_listing_dataset_versions", lambda: {radar_app.DATASET_LISTINGS: 7})
    def projected_counts(*args, **kwargs):
        calls["counts"] = kwargs
        return {"total": 206, "signals": 37}
    monkeypatch.setattr(radar_app, "load_counts", projected_counts)
    html = radar_app.app.test_client().get("/binh-duong/phuong-hiep-thanh").get_data(as_text=True)
    assert "206 tin" in html and "37 tín hiệu" in html
    assert "204 tin" not in html
    assert calls["counts"]["listings_version"] == 7
    assert calls["counts"]["sources"] == ["facebook"]
    assert calls["counts"]["date_range"] == "1m"
    monkeypatch.setenv("RADAR_LISTING_READ_MODEL_ENABLED", "0")
    calls.pop("counts")
    html = radar_app.app.test_client().get("/binh-duong/phuong-hiep-thanh").get_data(as_text=True)
    assert "204 tin" in html
    assert "counts" not in calls

