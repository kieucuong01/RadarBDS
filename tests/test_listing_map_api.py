import json
from unittest import mock

import pytest


LISTING_MAP_TRACK_ACTIONS = {
    "listing_map_opened",
    "listing_map_closed",
    "listing_map_base_layer_changed",
    "listing_map_group_selected",
    "listing_map_retry",
}


def _client():
    import app as app_module

    app_module.app.config.update(TESTING=True)
    return app_module, app_module.app.test_client()


def _safe_summary(**_kwargs):
    return {
        "mode": "signals",
        "summary": {
            "total": 0,
            "mapped": 0,
            "unmapped_count": 0,
            "exact_count": 0,
            "road_count": 0,
            "landmark_count": 0,
            "nearby_count": 0,
            "ward_count": 0,
        },
        "locations": [],
    }


def test_map_summary_requires_known_mode():
    app_module, client = _client()

    with mock.patch.object(
        app_module,
        "load_listing_map_summary",
        side_effect=_safe_summary,
    ):
        assert client.get("/api/map-listings").status_code == 400
        assert client.get("/api/map-listings?mode=market").status_code == 400
        assert client.get("/api/map-listings?mode=signals").status_code == 200
        assert client.get("/api/map-listings?mode=all").status_code == 200


def test_saved_map_markers_are_personal_even_with_a_shared_summary(monkeypatch):
    app_module, client = _client()
    summary = _safe_summary()
    summary["locations"] = [{"location_key": "road:A", "listing_count": 3}]
    monkeypatch.setattr(app_module, "load_listing_map_summary", lambda **kw: summary)
    monkeypatch.setattr(app_module, "map_favorite_counts", lambda user_id, **kw: {"road:A": 2} if user_id == 9 else {})
    for user, expected in [({"id": 9}, 2), ({"id": 10}, 0), (None, 0)]:
        monkeypatch.setattr(app_module, "current_user", lambda: user)
        response = client.get("/api/map-listings?mode=all")
        assert response.get_json()["locations"][0].get("favorite_count", 0) == expected
    assert "favorite_count" not in summary["locations"][0]


def test_map_endpoint_passes_normalized_filters_and_guest_source_policy():
    app_module, client = _client()
    captured = {}

    def loader(**kwargs):
        captured.update(kwargs)
        return _safe_summary()

    query = (
        "mode=all&city=THỦ+DẦU+MỘT&ward=Phú+Lợi"
        "&source=guland&prop_type=dat_nen&only_drops=1&mos_min=25"
        "&area_min=80&area_max=150&price_min=1&price_max=3"
        "&area_range=90:120&price_range=1.5:2.5"
        "&q=DX+43&date_range=1m&complete=1"
    )
    with mock.patch.object(
        app_module,
        "load_listing_map_summary",
        side_effect=loader,
    ):
        response = client.get(f"/api/map-listings?{query}")

    assert response.status_code == 200
    filters = captured["filters"]
    assert captured["mode"] == "all"
    assert captured["tier"] == "guest"
    assert filters.city == "THỦ DẦU MỘT"
    assert filters.wards == ("Phú Lợi",)
    assert filters.sources == ("facebook",)
    assert filters.include_guland_high_activity is False
    assert filters.prop_types == ("dat_nen",)
    assert filters.only_drops is False
    assert filters.mos_min == 15.0
    assert filters.area_min == 80
    assert filters.area_max == 150
    assert filters.price_min == 1
    assert filters.price_max == 3
    assert filters.area_ranges == ((90.0, 120.0),)
    assert filters.price_ranges == ((1.5, 2.5),)
    assert filters.keyword == "DX 43"
    assert filters.date_range == "1m"
    assert filters.complete_only is True


@pytest.mark.parametrize(
    ("tier", "query", "expected"),
    [
        ("guest", "mos_min=10", 15.0),
        ("free", "mos_min=10", 15.0),
        ("vip", "", 15.0),
        ("vip", "mos_min=10", 10.0),
        ("admin", "mos_min=12.5", 12.5),
    ],
)
def test_signal_map_uses_tier_aware_mos(monkeypatch, tier, query, expected):
    import app as app_module
    import auth.core as auth_core

    captured = {}
    monkeypatch.setattr(app_module, "current_tier", lambda: tier)
    monkeypatch.setattr(auth_core, "current_tier", lambda: tier)

    def loader(**kwargs):
        captured.update(kwargs)
        return {
            "mode": "signals",
            "summary": {"total": 0, "mapped": 0, "unmapped_count": 0},
            "locations": [],
        }

    monkeypatch.setattr(app_module, "load_listing_map_summary", loader)

    suffix = f"&{query}" if query else ""
    response = app_module.app.test_client().get(
        f"/api/map-listings?mode=signals{suffix}"
    )

    assert response.status_code == 200
    assert captured["mode"] == "signals"
    assert captured["filters"].mos_min == expected


def test_map_items_validate_location_paging_and_strip_sensitive_fields():
    app_module, client = _client()

    unsafe = {
        "items": [{
            "id": 1,
            "title": "Tin chính chủ 0909 123 456",
            "url": "https://secret.test",
            "phone": "0909",
            "contact_phone": "0909",
            "description": "private",
            "seller_name": "Broker",
            "evidence_text": "private evidence",
            "source_url": "https://secret.test/source",
        }],
        "total": 1,
        "page": 1,
        "limit": 50,
    }
    with mock.patch.object(
        app_module,
        "load_listing_map_items",
        return_value=unsafe,
    ) as loader:
        assert client.get(
            "/api/map-listing-items?mode=signals"
        ).status_code == 400
        assert client.get(
            "/api/map-listing-items?mode=signals&location_key=bad:key"
        ).status_code == 400
        assert client.get(
            "/api/map-listing-items?mode=signals"
            "&location_key=ward:thu-dau-mot:phu-loi&page=0"
        ).status_code == 400
        response = client.get(
            "/api/map-listing-items?mode=signals"
            "&location_key=ward:thu-dau-mot:phu-loi&page=1&limit=500"
        )
        assert client.get(
            "/api/map-listing-items?mode=signals"
            "&location_key=landmark:thu-dau-mot:phu-loi:tdc-a&page=1"
        ).status_code == 200
        assert client.get(
            "/api/map-listing-items?mode=signals"
            "&location_key=nearby:thu-dau-mot:phu-loi:dx-43:near&page=1"
        ).status_code == 400
        assert client.get(
            "/api/map-listing-items?mode=signals"
            "&location_key=unknown:thu-dau-mot&page=1"
        ).status_code == 400

    assert response.status_code == 200
    assert any(
        call.kwargs["limit"] == 50
        for call in loader.call_args_list
    )
    text = json.dumps(response.get_json())
    for forbidden in (
        "0909 123 456",
        '"url"',
        '"phone"',
        '"contact_phone"',
        '"description"',
        '"seller_name"',
        '"evidence_text"',
        '"source_url"',
    ):
        assert forbidden not in text


def test_map_items_preserve_phone_in_title_for_admin_only():
    app_module, client = _client()
    payload = {
        "items": [{"id": 1, "title": "Liên hệ 0909 123 456"}],
        "total": 1,
        "page": 1,
        "limit": 20,
    }

    with (
        mock.patch.object(app_module, "current_tier", return_value="admin"),
        mock.patch.object(
            app_module,
            "load_listing_map_items",
            return_value=payload,
        ),
    ):
        response = client.get(
            "/api/map-listing-items?mode=signals"
            "&location_key=ward:thu-dau-mot:phu-loi&page=1"
        )

    assert response.status_code == 200
    assert response.get_json()["items"][0]["title"] == "Liên hệ 0909 123 456"


def test_listing_map_tracking_actions_are_allowlisted_and_privacy_bounded(
    monkeypatch,
):
    app_module, client = _client()
    recorded = []
    monkeypatch.setattr(
        app_module,
        "log_audit",
        lambda **payload: recorded.append(payload),
    )
    monkeypatch.setattr(app_module, "current_user", lambda: None)
    monkeypatch.setattr(app_module, "current_tier", lambda: "guest")

    for action in LISTING_MAP_TRACK_ACTIONS:
        assert action in app_module.ALLOWED_TRACK_ACTIONS
        response = client.post(
            "/api/track",
            json={
                "action": action,
                "listing_id": 42,
                "context": {
                    "mode": "signals",
                    "precision": "road",
                    "listing_count": 3.4,
                    "mapped_count": 8,
                    "unmapped_count": -2,
                    "group_count": 4,
                    "layer_ids": [
                        "street",
                        "planning-land-use",
                        "BAD VALUE",
                    ],
                    "base_layer_id": "satellite",
                    "close_reason": "browser_back",
                    "lat": 10.99,
                    "lng": 106.67,
                    "location_key": "road:secret",
                    "keyword": "secret",
                },
            },
        )
        assert response.status_code == 200

    expected_context = {
        "mode": "signals",
        "precision": "road",
        "listing_count": 3,
        "mapped_count": 8,
        "unmapped_count": 0,
        "group_count": 4,
        "layer_ids": ["street", "planning-land-use"],
        "base_layer_id": "satellite",
        "close_reason": "browser_back",
    }
    assert len(recorded) == len(LISTING_MAP_TRACK_ACTIONS)
    assert all(item["context"] == expected_context for item in recorded)
    assert all(item["listing_id"] is None for item in recorded)


@pytest.mark.parametrize("tier", ("guest", "free", "vip"))
def test_map_override_admin_endpoints_reject_non_admin(tier):
    app_module, client = _client()

    with mock.patch.object(app_module, "current_tier", return_value=tier):
        assert client.get(
            "/admin/api/map-location-overrides?listing_id=42"
        ).status_code == 403
        assert client.put(
            "/admin/api/map-location-overrides/group",
            json={"location_key": "road:thu-dau-mot:phu-loi:dx-43"},
        ).status_code == 403
        assert client.delete(
            "/admin/api/map-location-overrides/listing/42"
        ).status_code == 403


def test_map_override_admin_mutations_reject_cross_origin_even_without_session_cookie():
    app_module, client = _client()

    with mock.patch.object(app_module, "current_tier", return_value="admin"):
        response = client.put(
            "/admin/api/map-location-overrides/group",
            headers={"Origin": "https://evil.example"},
            json={"location_key": "road:thu-dau-mot:phu-loi:dx-43"},
        )

    assert response.status_code == 403
    assert response.get_json() == {"ok": False, "error": "cross_site_request"}


def test_map_override_admin_endpoints_save_and_reset_without_public_cache():
    app_module, client = _client()
    group_key = "road:thu-dau-mot:phu-loi:dx-43"
    payload = {
        "location_key": group_key,
        "lat": 11.052345,
        "lng": 106.666789,
        "verification_source": "seller_confirmed",
        "note": "Chủ đất xác nhận.",
        "evidence_url": "",
    }
    saved = {**payload, "active": True, "updated_by": "admin"}
    reset = {**saved, "active": False}

    with (
        mock.patch.object(app_module, "current_tier", return_value="admin"),
        mock.patch.object(app_module, "_admin_actor", return_value="admin"),
        mock.patch.object(
            app_module,
            "save_group_map_location_override",
            return_value=saved,
        ) as save_group,
        mock.patch.object(
            app_module,
            "reset_group_map_location_override",
            return_value=reset,
        ) as reset_group,
        mock.patch.object(app_module, "clear_listing_map_cache") as clear_cache,
    ):
        saved_response = client.put(
            "/admin/api/map-location-overrides/group",
            json=payload,
        )
        reset_response = client.delete(
            "/admin/api/map-location-overrides/group",
            json={"location_key": group_key},
        )

    assert saved_response.status_code == 200
    assert saved_response.get_json()["override"]["active"] is True
    assert reset_response.status_code == 200
    assert reset_response.get_json()["override"]["active"] is False
    assert saved_response.headers["Cache-Control"] == "private, no-store"
    assert "X-Radar-Public-Cache" not in saved_response.headers
    save_group.assert_called_once()
    reset_group.assert_called_once()
    assert clear_cache.call_count == 2


def test_map_override_admin_endpoint_maps_domain_errors_and_loads_state():
    app_module, client = _client()
    from services.listing_map_overrides import MapLocationOverrideError

    with (
        mock.patch.object(app_module, "current_tier", return_value="admin"),
        mock.patch.object(
            app_module,
            "load_map_location_override_state",
            return_value={"group": None, "listing": {"listing_id": 42}},
        ) as load_state,
    ):
        state_response = client.get(
            "/admin/api/map-location-overrides?listing_id=42"
        )

    assert state_response.status_code == 200
    assert state_response.get_json()["listing"]["listing_id"] == 42
    load_state.assert_called_once_with(location_key="", listing_id=42)

    with (
        mock.patch.object(app_module, "current_tier", return_value="admin"),
        mock.patch.object(
            app_module,
            "save_listing_map_location_override",
            side_effect=MapLocationOverrideError("coordinate_out_of_bounds"),
        ),
    ):
        error_response = client.put(
            "/admin/api/map-location-overrides/listing/42",
            json={"lat": 9, "lng": 106},
        )

    assert error_response.status_code == 400
    assert error_response.get_json() == {
        "ok": False,
        "error": "coordinate_out_of_bounds",
    }
