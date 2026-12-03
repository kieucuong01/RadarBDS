import sqlite3

import pytest

from services import market_data


@pytest.mark.parametrize(("listing_id", "tier", "expected"), [
    (1, "guest", ["first", "second"]), (2, "guest", None),
    (2, "admin", []), (3, "admin", None), (4, "vip", None),
    (5, "guest", None),
])
def test_gallery_applies_detail_visibility_and_image_order(monkeypatch, listing_id, tier, expected):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE listings(id, source, is_blacklisted, review_hidden);
        INSERT INTO listings VALUES (1,'facebook',0,0), (2,'guland',0,0),
            (3,'facebook',0,1), (4,'facebook',1,0);
        CREATE TABLE listing_images(id, listing_id, img_type, img_order, local_path, img_url);
        INSERT INTO listing_images VALUES (1,1,'photo',2,'','second'), (2,1,'photo',1,'','first');
    """)
    monkeypatch.setattr(market_data, "_open_read_conn", lambda _: conn)
    monkeypatch.setattr(market_data, "resolve_image_url", lambda local, remote: remote)
    assert market_data.load_listing_gallery(None, listing_id, tier) == expected
