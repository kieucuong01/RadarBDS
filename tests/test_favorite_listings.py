import shutil
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class FavoriteListingsTest(unittest.TestCase):
    def setUp(self):
        from db import connection
        from db.schema import init_schema
        import app as app_module

        self.tmpdir = Path(tempfile.mkdtemp())
        self.db_path = self.tmpdir / "radar_favorites.db"
        self.token = uuid.uuid4().hex
        self.url = f"https://favorite-listings-{self.token}.test/listing"
        self.session_token = f"favorite-listings-{self.token}"
        self.user_identifier = f"favorite-listings-{self.token}@test.local"
        connection.close_all()
        self.patches = [
            mock.patch.object(connection, "DB_PATH", self.db_path),
            mock.patch.object(app_module.db_mod, "DB_PATH", self.db_path),
        ]
        for p in self.patches:
            p.start()

        init_schema()
        self.client = app_module.app.test_client()
        self._delete_test_rows()
        self.listing_id = self._seed_listing()

    def tearDown(self):
        from db import connection

        self._delete_test_rows()
        connection.close_all()
        for p in reversed(self.patches):
            p.stop()
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def _delete_test_rows(self):
        from db.connection import get_conn

        with get_conn() as conn:
            conn.execute("DELETE FROM user_sessions WHERE token = ?", (self.session_token,))
            has_favorites = bool(conn.execute(
                """
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema='public' AND table_name='user_favorite_listings'
                """
            ).fetchone())
            user = conn.execute("SELECT id FROM users WHERE identifier = ?", (self.user_identifier,)).fetchone()
            if user and has_favorites:
                conn.execute("DELETE FROM user_favorite_listings WHERE user_id = ?", (user["id"],))
            row = conn.execute("SELECT id FROM listings WHERE url = ?", (self.url,)).fetchone()
            if row:
                if has_favorites:
                    conn.execute("DELETE FROM user_favorite_listings WHERE listing_id = ?", (row["id"],))
                conn.execute("DELETE FROM listings WHERE id = ?", (row["id"],))
            conn.execute("DELETE FROM users WHERE identifier = ?", (self.user_identifier,))

    def _login_as_free(self):
        from auth.core import SESSION_COOKIE_NAME
        from db.connection import get_conn

        with get_conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO users (identifier, identifier_type, password_hash, tier)
                VALUES (?, 'email', 'hash', 'free')
                """,
                (self.user_identifier,),
            )
            conn.execute(
                """
                INSERT INTO user_sessions (token, user_id, expires_at)
                VALUES (?, ?, '2099-01-01T00:00:00')
                """,
                (self.session_token, cur.lastrowid),
            )
        try:
            self.client.set_cookie(SESSION_COOKIE_NAME, self.session_token)
        except TypeError:
            self.client.set_cookie("localhost", SESSION_COOKIE_NAME, self.session_token)

    def _seed_listing(self):
        from db.connection import get_conn

        with get_conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO listings (
                    source, source_id, url, title, ward, area_m2, property_type,
                    price_ty, price_per_m2, probably_sold, possibly_duplicate
                ) VALUES (
                    'facebook', ?, ?, 'Favorite test listing', 'FavoriteWard',
                    90, 'dat_nen', 1.8, 20, 0, 0
                )
                """,
                (f"favorite-{self.token}", self.url),
            )
            return cur.lastrowid

    def test_guest_cannot_save_favorite(self):
        res = self.client.post(f"/api/favorites/{self.listing_id}")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.get_json()["error"], "tier_required")

    def test_map_favorite_follows_save_remove_and_filters(self):
        from db.connection import get_conn
        from services.listing_map import MapFilters, map_favorite_counts

        self._login_as_free()
        key = "road:" + self.token
        with get_conn() as conn:
            uid = conn.execute("SELECT id FROM users WHERE identifier=?", (self.user_identifier,)).fetchone()["id"]
            conn.execute("""INSERT INTO listing_map_locations
                (listing_id, lat, lng, location_precision, location_key, location_label,
                 source, resolver_version, listing_location_signature)
                VALUES (?,11,106,'road',?,'Test','OpenStreetMap','test',?)""",
                         (self.listing_id, key, self.token))
        def counts(filters):
            return map_favorite_counts(user_id=uid, mode="all", tier="free", filters=filters)
        self.client.post(f"/api/favorites/{self.listing_id}")
        self.assertEqual(counts(MapFilters(date_range="all")).get(key), 1)
        self.assertNotIn(key, counts(MapFilters(wards=("OtherWard",))))
        self.client.delete(f"/api/favorites/{self.listing_id}")
        self.assertNotIn(key, counts(MapFilters(date_range="all")))

    def test_logged_in_user_can_add_list_and_remove_favorite(self):
        self._login_as_free()

        saved = self.client.post(f"/api/favorites/{self.listing_id}")
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.get_json(), {"ok": True, "listing_id": self.listing_id, "favorite": True})

        listed = self.client.get("/api/favorites")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.get_json()["listing_ids"], [self.listing_id])

        removed = self.client.delete(f"/api/favorites/{self.listing_id}")
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(removed.get_json(), {"ok": True, "listing_id": self.listing_id, "favorite": False})

        listed_after = self.client.get("/api/favorites")
        self.assertEqual(listed_after.get_json()["listing_ids"], [])

    def test_cannot_favorite_missing_listing(self):
        self._login_as_free()

        res = self.client.post("/api/favorites/999999999")

        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.get_json(), {"ok": False, "error": "not_found"})

    def test_alerts_are_off_by_default_and_free_cannot_enable(self):
        self._login_as_free()
        self.client.post(f"/api/favorites/{self.listing_id}")
        self.assertEqual(self.client.get('/api/favorites').get_json()['items'],
                         [{'listing_id': self.listing_id, 'alert_enabled': False}])
        self.assertEqual(self.client.patch(f'/api/favorites/{self.listing_id}', json={'alert_enabled': True}).status_code, 403)
        self.assertEqual(self.client.patch(f'/api/favorites/{self.listing_id}', json={'alert_enabled': 'false'}).status_code, 400)

    def test_vip_alert_baseline_is_stable_until_disabled_and_reenabled(self):
        from db.connection import get_conn
        self._login_as_free()
        with get_conn() as conn:
            conn.execute("UPDATE users SET tier='vip' WHERE identifier=?", (self.user_identifier,))
        self.client.post(f"/api/favorites/{self.listing_id}")
        url = f'/api/favorites/{self.listing_id}'
        self.assertEqual(self.client.patch(url, json={'alert_enabled': True}).status_code, 200)
        with get_conn() as conn:
            baseline = dict(conn.execute('SELECT * FROM user_favorite_listings WHERE listing_id=?', (self.listing_id,)).fetchone())
            conn.execute('UPDATE listings SET price_ty=1.5 WHERE id=?', (self.listing_id,))
        self.client.patch(url, json={'alert_enabled': True})
        with get_conn() as conn:
            row = conn.execute('SELECT * FROM user_favorite_listings WHERE listing_id=?', (self.listing_id,)).fetchone()
            self.assertEqual(row['alert_price_ty'], baseline['alert_price_ty'])
            self.assertEqual(row['alert_enabled_at'], baseline['alert_enabled_at'])
        self.client.patch(url, json={'alert_enabled': False})
        self.client.patch(url, json={'alert_enabled': True})
        with get_conn() as conn:
            row = conn.execute('SELECT alert_price_ty FROM user_favorite_listings WHERE listing_id=?', (self.listing_id,)).fetchone()
        self.assertEqual(row['alert_price_ty'], 1.5)

    def test_cannot_enable_alert_for_unsaved_listing(self):
        from db.connection import get_conn
        self._login_as_free()
        with get_conn() as conn:
            conn.execute("UPDATE users SET tier='vip' WHERE identifier=?", (self.user_identifier,))
        self.assertEqual(self.client.patch(f'/api/favorites/{self.listing_id}', json={'alert_enabled': True}).status_code, 404)

    def test_saved_listings_page_renders_grid_and_reuses_signal_modal(self):
        res = self.client.get("/bds-da-luu")

        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("window.RADAR_SAVED_PAGE = true;", html)
        self.assertIn('id="savedListingsGrid"', html)
        self.assertIn('id="signalModal"', html)
        self.assertIn("loadSavedListingsPage(true)", html)
        self.assertIn("saved-header-brand", html)
        self.assertIn("mobile-scroll-lock-20260802", html)

        signals_js = (Path(__file__).resolve().parent.parent / "static" / "js" / "main" / "signals.js").read_text(encoding="utf-8")
        self.assertIn("primary_img: images[0] || ''", signals_js)
        self.assertIn("imgs: images", signals_js)

    def test_account_menu_links_to_saved_listings_after_watchlist(self):
        self._login_as_free()

        res = self.client.get("/bds-da-luu")

        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        menu = html[html.index('id="userMenuDropdown"'):html.index("RadarAuth.logout()", html.index('id="userMenuDropdown"'))]
        self.assertLess(menu.index("RadarAuth.openWatchlistModal()"), menu.index("window.location.href='/bds-da-luu'"))
        self.assertIn("window.location.href='/bds-da-luu'", menu)


if __name__ == "__main__":
    unittest.main()
