import sys
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class LotHistoryApiTest(unittest.TestCase):
    def setUp(self):
        from db import connection
        from db.schema import init_schema
        import app as app_module

        self.token = uuid.uuid4().hex
        self.url_prefix = f"https://lot-history-{self.token}.test"
        self.listing_ids = []
        connection.close_all()

        init_schema()
        self._delete_test_rows()
        self.client = app_module.app.test_client()
        self._seed()

    def tearDown(self):
        from db import connection

        self._delete_test_rows()
        connection.close_all()

    def _delete_test_rows(self):
        from db.connection import get_conn

        with get_conn() as conn:
            rows = conn.execute(
                "SELECT id FROM listings WHERE url LIKE ?",
                (f"{self.url_prefix}%",),
            ).fetchall()
            ids = {r["id"] for r in rows}
            ids.update(self.listing_ids)
            if not ids:
                return
            placeholders = ",".join("?" * len(ids))
            params = list(ids)
            conn.execute(f"DELETE FROM price_history WHERE listing_id IN ({placeholders})", params)
            conn.execute(f"DELETE FROM valuation_results WHERE listing_id IN ({placeholders})", params)
            conn.execute(f"DELETE FROM listing_images WHERE listing_id IN ({placeholders})", params)
            conn.execute(f"DELETE FROM legal_verifications WHERE listing_id IN ({placeholders})", params)
            conn.execute(f"DELETE FROM listings WHERE id IN ({placeholders})", params)

    def _insert_listing(self, conn, **kw):
        defaults = {
            "source": "facebook",
            "source_id": f"src-{self.token}",
            "url": f"{self.url_prefix}/src",
            "title": "Listing",
            "ward": f"LotWard{self.token[:8]}",
            "area_m2": 100,
            "property_type": "dat_nen",
            "price_ty": 2.0,
            "price_per_m2": 20,
            "price_first_ty": 2.0,
            "price_dropped": 0,
            "price_drop_pct": None,
            "probably_sold": 0,
            "possibly_duplicate": 0,
            "duplicate_of_id": None,
            "description": "Listing",
            "frontage_m": None,
            "depth_m": None,
            "contact_phone": None,
            "posted_at": "2026-05-01",
        }
        defaults.update(kw)
        cur = conn.execute("""
            INSERT INTO listings (
                source, source_id, url, title, ward, area_m2, property_type,
                price_ty, price_per_m2, price_first_ty, price_dropped,
                price_drop_pct, probably_sold, possibly_duplicate, duplicate_of_id,
                description, frontage_m, depth_m, contact_phone, posted_at
            ) VALUES (
                :source, :source_id, :url, :title, :ward, :area_m2, :property_type,
                :price_ty, :price_per_m2, :price_first_ty, :price_dropped,
                :price_drop_pct, :probably_sold, :possibly_duplicate, :duplicate_of_id,
                :description, :frontage_m, :depth_m, :contact_phone, :posted_at
            )
        """, defaults)
        listing_id = cur.lastrowid
        self.listing_ids.append(listing_id)
        return listing_id

    def _seed(self):
        from db.connection import get_conn

        with get_conn() as conn:
            self.canonical_id = self._insert_listing(
                conn,
                source_id=f"fb-old-{self.token}",
                url=f"{self.url_prefix}/fb-old",
                title="Facebook canonical",
                posted_at="2026-05-01",
            )
            self.facebook_same_price_id = self._insert_listing(
                conn,
                source_id=f"fb-same-{self.token}",
                url=f"{self.url_prefix}/fb-same",
                title="Facebook same price repost",
                price_ty=2.0,
                possibly_duplicate=1,
                duplicate_of_id=self.canonical_id,
                posted_at="2026-05-03",
            )
            self.guland_same_price_id = self._insert_listing(
                conn,
                source="guland",
                source_id=f"gl-same-{self.token}",
                url=f"{self.url_prefix}/gl-same",
                title="Guland same price repost",
                price_ty=2.0,
                possibly_duplicate=1,
                duplicate_of_id=self.canonical_id,
                posted_at="2026-05-04",
            )
            self.guland_drop_id = self._insert_listing(
                conn,
                source="guland",
                source_id=f"gl-drop-{self.token}",
                url=f"{self.url_prefix}/gl-drop",
                title="Guland lower repost",
                price_ty=1.9,
                price_first_ty=2.0,
                price_dropped=1,
                price_drop_pct=5.0,
                possibly_duplicate=1,
                duplicate_of_id=self.canonical_id,
                posted_at="2026-05-05",
            )

    def test_signal_card_compares_last_reliable_repost_and_then_same_post_edits(self):
        from db.connection import get_conn
        from services.signal_price_history import load_card_price_history

        with get_conn() as conn:
            card = {"id": self.canonical_id, "source": "facebook", "price_ty": 2.0}

            def summary():
                return load_card_price_history(conn, [card], "guest").get(self.canonical_id)

            # Newer linked posts cannot prove that the displayed price fell.
            self.assertIsNone(summary())
            conn.execute("""
                UPDATE listings SET title='Đất nền đường DX43', frontage_m=5, depth_m=20
                WHERE id IN (?, ?)
            """, (self.canonical_id, self.facebook_same_price_id))
            conn.execute("UPDATE listings SET posted_at='2026-05-10' WHERE id=?", (self.canonical_id,))
            self._insert_listing(
                conn, source_id="old-" + self.token, url=self.url_prefix + "/older",
                title="Đất nền đường DX43", price_ty=2.5, frontage_m=5, depth_m=20,
                possibly_duplicate=1, duplicate_of_id=self.canonical_id, posted_at="2026-05-01",
            )
            for index in range(10):
                self._insert_listing(
                    conn, source_id=f"unchanged-{index}-{self.token}",
                    url=f"{self.url_prefix}/unchanged-{index}",
                    title="Đất nền đường DX43", price_ty=2.0, frontage_m=5, depth_m=20,
                    possibly_duplicate=1, duplicate_of_id=self.canonical_id, posted_at="2026-05-08",
                )
            self.assertEqual(summary(), {"kind": "repost", "previous_price_ty": 2.5,
                                         "change_pct": -20, "date": "2026-05-10"})
            conn.execute("UPDATE listings SET price_ty=2.4 WHERE id=?", (self.facebook_same_price_id,))
            self.assertEqual(summary()["change_pct"], -16.67)
            conn.execute("UPDATE listings SET review_hidden=1 WHERE id=?", (self.facebook_same_price_id,))
            self.assertEqual(summary()["previous_price_ty"], 2.5)
            conn.executemany("""
                INSERT INTO price_history(listing_id, price_ty, recorded_at) VALUES (?, ?, ?)
            """, [(self.canonical_id, 2.2, "2026-05-11"), (self.canonical_id, 2, "2026-05-12"),
                  (self.canonical_id, 2, "2026-05-13")])
            self.assertEqual(summary(), {"kind": "same_post", "previous_price_ty": 2.2,
                                         "change_pct": -9.09, "date": "2026-05-12"})
            conn.executemany("""
                INSERT INTO price_history(listing_id, price_ty, recorded_at) VALUES (?, ?, ?)
            """, [(self.canonical_id, 1.8, "2026-05-14"), (self.canonical_id, 2, "2026-05-15")])
            from services.signal_read_model import refresh_signal_card_read_model
            second_id = self._insert_listing(conn, source='guland', source_id='mixed-current-' + self.token,
                                             url=self.url_prefix + '/mixed-current', price_ty=2.5,
                                             posted_at='2026-11-05')
            self._insert_listing(conn, source='guland', source_id='mixed-previous-' + self.token,
                                 url=self.url_prefix + '/mixed-previous', price_ty=3,
                                 posted_at='2026-11-05', possibly_duplicate=1, duplicate_of_id=second_id)
            refresh_signal_card_read_model(conn, listing_ids=(self.canonical_id, second_id))
            self.assertEqual(summary()["change_pct"], 11.11)
            self.assertFalse(conn.execute("SELECT price_dropped FROM listings WHERE id=?", (self.canonical_id,)).fetchone()[0])
            self.assertFalse(conn.execute("SELECT price_dropped FROM signal_card_read_model WHERE listing_id=?", (self.canonical_id,)).fetchone()[0])
            card["price_ty"] = 1.9
            self.assertIsNone(summary())  # A stale projection cannot describe a new price.

    def test_guland_card_compares_confirmed_same_day_lot_prices(self):
        from db.connection import get_conn
        from services.signal_price_history import load_card_price_history

        with get_conn() as conn:
            conn.execute("UPDATE listings SET review_hidden=1 WHERE duplicate_of_id=?", (self.canonical_id,))
            conn.execute("""
                UPDATE listings SET source='guland', price_ty=4.3, posted_at='2026-11-05'
                WHERE id=?
            """, (self.canonical_id,))
            older = self._insert_listing(
                conn, source='guland', source_id='lot-price-' + self.token,
                url=self.url_prefix + '/same-day-price', price_ty=4.99,
                posted_at='2026-11-05', possibly_duplicate=1, duplicate_of_id=self.canonical_id,
            )
            card = {"id": self.canonical_id, "source": "guland", "price_ty": 4.3}
            summary = load_card_price_history(conn, [card], "admin")[self.canonical_id]
            self.assertEqual(summary, {"kind": "same_lot", "previous_price_ty": 4.99,
                                       "change_pct": -13.83, "date": "2026-11-05"})
            from services.signal_read_model import refresh_signal_card_read_model
            refresh_signal_card_read_model(conn, listing_ids=(self.canonical_id,))
            raw = conn.execute("SELECT price_dropped, price_drop_pct FROM listings WHERE id=?", (self.canonical_id,)).fetchone()
            projected = conn.execute("SELECT price_dropped, price_drop_pct FROM signal_card_read_model WHERE listing_id=?", (self.canonical_id,)).fetchone()
            self.assertEqual(tuple(raw), (1, 13.83))
            self.assertEqual(tuple(projected), (True, 13.83))
            self.assertEqual(load_card_price_history(conn, [card], "guest"), {})
            conn.execute("UPDATE listings SET review_hidden=1 WHERE id=?", (older,))
            refresh_signal_card_read_model(conn, listing_ids=(self.canonical_id,))
            self.assertIsNone(load_card_price_history(conn, [card], "admin")[self.canonical_id])
            card["price_ty"] = 4.0
            self.assertNotIn(self.canonical_id, load_card_price_history(conn, [card], "admin"))

    def test_guest_comparison_counts_only_distinct_visible_sales_in_the_segment(self):
        from datetime import date, timedelta
        from db.connection import get_conn

        with get_conn() as conn:
            eligible = self._insert_listing(conn, url=self.url_prefix + "/sale", source_id="sale-" + self.token,
                                            price_per_m2=45, posted_at=date.today().isoformat())
            # A recrawl cannot make an old post a fresh comparison.
            old = self._insert_listing(conn, url=self.url_prefix + "/old", source_id="old-" + self.token,
                                       posted_at=(date.today()-timedelta(days=120)).isoformat())
            conn.execute("UPDATE listings SET last_seen_at=CURRENT_TIMESTAMP WHERE id=?", (old,))
            self._insert_listing(conn, url=self.url_prefix + "/same-post", source_id="fb-old-" + self.token)
            for column, value in [
                ("tx_type", "thue"), ("area_m2", 200), ("property_type", "nha_dat"),
                ("review_hidden", 1), ("suspicious_bait", 1), ("is_blacklisted", 1),
                ("duplicate_of_id", self.canonical_id),
            ]:
                listing = self._insert_listing(conn, url=self.url_prefix + "/" + column,
                                               source_id=column + self.token)
                conn.execute(f"UPDATE listings SET {column}=? WHERE id=?", (value, listing))
            for column, value in [
                ("source_status", "inactive"),
                ("extraction_quality_flags", "price_area_inconsistent"),
                ("extraction_quality_flags", "review_bad_extraction"),
                ("extraction_quality_flags", "missing_area_evidence"),
                ("extraction_quality_flags", "approximate_price_text"),
            ]:
                listing = self._insert_listing(conn, url=self.url_prefix + "/bad-" + str(len(self.listing_ids)),
                                               source_id="bad-" + str(len(self.listing_ids)) + self.token,
                                               posted_at=date.today().isoformat())
                conn.execute(f"UPDATE listings SET {column}=? WHERE id=?", (value, listing))
        data = self.client.get(f"/api/history/{self.canonical_id}").get_json()
        self.assertEqual([r["id"] for r in data["comps"]], [eligible])
        self.assertEqual(data["comps"][0]["asking_ppm2"], 45)
        self.assertIn("1 tin chỉ để tham khảo thêm", data["comparison_summary"])

    def test_close_comparison_survives_candidate_cap_and_uses_real_price_activity(self):
        from datetime import date, timedelta
        from db.connection import get_conn
        from services.listing_comparables import load_listing_comparison

        with get_conn() as conn:
            conn.execute("UPDATE listings SET road_tier=2, tho_cu_m2=60 WHERE id=?", (self.canonical_id,))
            for index in range(42):
                row_id = self._insert_listing(conn, url=f"{self.url_prefix}/broad-{index}",
                                              source_id=f"broad-{index}-{self.token}",
                                              posted_at=date.today().isoformat())
                conn.execute("UPDATE listings SET road_tier=2 WHERE id=?", (row_id,))
            close_id = self._insert_listing(conn, url=self.url_prefix+"/close", source_id="close-"+self.token,
                                            area_m2=110, posted_at=(date.today()-timedelta(days=120)).isoformat())
            conn.execute("UPDATE listings SET road_tier=2, tho_cu_m2=66, price_updated_at=CURRENT_TIMESTAMP WHERE id=?", (close_id,))
            result = load_listing_comparison(conn, self.canonical_id, "guest")
            self.assertEqual(result["comps"][0]["id"], close_id)
            self.assertEqual(result["comps"][0]["comparison_group"], "close")
            self.assertEqual(result["comps"][0]["card_date_reason"], "price_updated")
            self.assertIn("Chỉ có 1 tin rao gần đặc điểm", result["comparison_summary"])
            self.assertEqual(len(result["comps"]), 18)

    def test_lot_history_includes_facebook_same_price_and_non_facebook_drop_only(self):
        response = self.client.get(f"/api/history/{self.canonical_id}")
        self.assertEqual(response.status_code, 200)
        lot_history = response.get_json()["lot_history"]
        ids = [row["id"] for row in lot_history]

        self.assertIn(self.canonical_id, ids)
        self.assertIn(self.facebook_same_price_id, ids)
        self.assertNotIn(self.guland_drop_id, ids)
        self.assertNotIn(self.guland_same_price_id, ids)

        import app as app_module
        from unittest import mock

        with mock.patch.object(app_module, "current_tier", return_value="admin"):
            admin_response = self.client.get(f"/api/history/{self.canonical_id}")
        self.assertIn(
            self.guland_drop_id,
            [row["id"] for row in admin_response.get_json()["lot_history"]],
        )

    def test_guland_related_prices_are_admin_only_and_separate_from_price_history(self):
        from unittest.mock import patch
        from db.connection import get_conn
        from services.guland_lot_prices import build_guland_duplicate_targets
        from services.market_data import group_price_drop_filter_sql

        with get_conn() as conn:
            def add(name, **changes):
                return self._insert_listing(conn, **{
                    "source": "guland", "source_id": f"{name}-{self.token}",
                    "url": f"{self.url_prefix}/{name}",
                    "area_m2": 102.0, "frontage_m": 5.1, "depth_m": 20.0,
                    "price_ty": 2.6, **changes,
                })

            def pin(listing_id, *, source="guland", precision="exact", latitude=11.1):
                conn.execute("""
                    INSERT INTO listing_map_locations (
                        listing_id, lat, lng, location_precision, location_key,
                        location_label, source, resolver_version, listing_location_signature
                    ) VALUES (?, ?, 106.6, ?, ?, 'test', ?, 'test', 'test')
                """, (listing_id, latitude, precision, str(listing_id), source))

            def photos(listing_id, names):
                for name in names:
                    conn.execute("""
                        INSERT INTO listing_images (listing_id, img_url)
                        VALUES (?, ?)
                    """, (listing_id, f"{self.url_prefix}/photos/{name}"))

            anchor = add("anchor", price_ty=2.9)
            point_match = add("point-match")
            residential_match = add("residential-match", frontage_m=None, depth_m=None)
            photo_match = add("photo-match", price_ty=2.8)
            map_approximation = add("approximate")
            non_guland_pin = add("non-guland-pin")
            reused_pin = add("reused-pin", frontage_m=7.0, depth_m=14.5)
            one_photo = add("one-photo")
            different_pin = add("different-pin")
            bad_price = add("bad-price")
            left_hidden = add("hidden")
            facebook = add("facebook", source="facebook")
            same_post = add("same-post", source_id=f"anchor-{self.token}")
            for row in (anchor, point_match, reused_pin, bad_price, left_hidden, facebook, same_post):
                pin(row)
            pin(residential_match)
            conn.execute("UPDATE listings SET tho_cu_m2=40 WHERE id IN (?, ?)", (anchor, residential_match))
            pin(different_pin, latitude=11.2)
            pin(map_approximation, precision="road")
            pin(non_guland_pin, source="OpenStreetMap")
            for row in (anchor, photo_match, different_pin):
                photos(row, [f"front.jpg?sig={row}", "garden.jpg"])
            photos(one_photo, ["front.jpg?sig=first", "front.jpg?sig=second"])
            ambiguous = add("ambiguous", area_m2=112.0)
            left = add("ambiguous-left", area_m2=112.0)
            right = add("ambiguous-right", area_m2=112.0)
            pin(left)
            pin(right, latitude=11.2)
            for row in (ambiguous, left, right):
                photos(row, ["shared-front.jpg", "shared-garden.jpg"])
            full_anchor = add("full-residential", area_m2=114.0, frontage_m=None, depth_m=None)
            full_candidate = add("same-full-residential", area_m2=114.0, frontage_m=None, depth_m=None)
            pin(full_anchor)
            pin(full_candidate)
            conn.execute("UPDATE listings SET tho_cu_m2=114 WHERE id IN (?, ?)", (full_anchor, full_candidate))
            conn.execute("UPDATE listings SET extraction_quality_flags='ambiguous_price_text' WHERE id=?", (bad_price,))
            conn.execute("UPDATE listings SET review_hidden=1 WHERE id=?", (left_hidden,))
            review_parent = add("review-parent", area_m2=220, price_ty=2.6)
            review_child = add("review-child", area_m2=220, price_ty=3.1)
            conn.execute("UPDATE listings SET possibly_duplicate=1, duplicate_of_id=? WHERE id=?",
                         (review_parent, review_child))
            conn.execute("""
                INSERT INTO price_history (listing_id, price_ty, price_per_m2, recorded_at)
                VALUES (?, 3.1, 14.09, '2026-04-01T10:00:00+07:00')
            """, (review_child,))
            self.assertFalse(conn.execute(f"""
                SELECT {group_price_drop_filter_sql('l.')} AS dropped FROM listings l WHERE l.id=?
            """, (review_parent,)).fetchone()["dropped"])
            automatic_parent = add("automatic-parent", area_m2=128, price_ty=2.6,
                                   posted_at="2026-05-02 08:00:00")
            pricier_same_day = add("pricier-same-day", area_m2=128, price_ty=3.0,
                                   posted_at="2026-05-02 12:00:00")
            cheaper_older = add("cheaper-older", area_m2=128, price_ty=2.5,
                               posted_at="2026-05-01 12:00:00")
            for row in (automatic_parent, pricier_same_day, cheaper_older):
                pin(row)
            targets = build_guland_duplicate_targets(conn, excluded_ids={anchor, same_post})
            self.assertEqual(targets.get(pricier_same_day), automatic_parent)
            self.assertEqual(targets.get(cheaper_older), automatic_parent)
            self.assertTrue({ambiguous, left, right, full_anchor, full_candidate}.isdisjoint(targets))
            conn.execute("""
                INSERT INTO price_history (listing_id, price_ty, price_per_m2, recorded_at)
                VALUES (?, 3.1, 30.39, '2026-04-01T10:00:00+07:00')
            """, (anchor,))

        self.assertEqual(self.client.get(f"/api/history/{anchor}").status_code, 404)
        with patch("app.current_tier", return_value="admin"):
            body = self.client.get(f"/api/history/{anchor}").get_json()
            facebook_body = self.client.get(f"/api/history/{facebook}").get_json()
            ambiguous_body = self.client.get(f"/api/history/{ambiguous}").get_json()
            full_residential_body = self.client.get(f"/api/history/{full_anchor}").get_json()
            reviewed = self.client.get(f"/api/history/{review_parent}").get_json()
            reviewed_child = self.client.get(f"/api/history/{review_child}").get_json()

        related = body["related_guland_prices"]
        self.assertEqual(related, [])
        self.assertEqual([row["id"] for row in reviewed["related_guland_prices"]], [review_child])
        self.assertEqual([row["id"] for row in reviewed_child["related_guland_prices"]], [review_parent])
        self.assertEqual(reviewed["related_guland_prices"][0]["price_ty"], 3.1)
        self.assertEqual(reviewed["price_comparison"]["previous_price_ty"], 3.1)
        self.assertEqual(reviewed["history"], [])
        self.assertEqual([row["id"] for row in reviewed["lot_history"]], [review_parent])
        self.assertEqual([row["price_ty"] for row in body["history"]], [3.1])
        self.assertEqual([row["id"] for row in body["lot_history"]], [anchor])
        self.assertNotIn("related_guland_prices", facebook_body)
        self.assertEqual(ambiguous_body["related_guland_prices"], [])
        self.assertEqual(full_residential_body["related_guland_prices"], [])
        with get_conn() as conn:
            states = conn.execute("""
                SELECT duplicate_of_id, possibly_duplicate, price_dropped
                FROM listings WHERE id IN (?, ?, ?)
            """, (anchor, point_match, photo_match)).fetchall()
            self.assertTrue(all(tuple(row) == (None, 0, 0) for row in states))

    def test_price_history_uses_post_date_for_merged_duplicate_snapshot(self):
        from db.connection import get_conn

        with get_conn() as conn:
            conn.execute("""
                INSERT INTO price_history (listing_id, price_ty, price_per_m2, recorded_at)
                VALUES (?, ?, ?, ?)
            """, (self.canonical_id, 2.0, 20.0, "2026-06-01 08:00:00"))
            conn.execute("""
                INSERT INTO price_history (listing_id, price_ty, price_per_m2, recorded_at)
                VALUES (?, ?, ?, ?)
            """, (self.facebook_same_price_id, 1.95, 19.5, "2026-06-03 08:00:00"))

        response = self.client.get(f"/api/history/{self.canonical_id}")
        self.assertEqual(response.status_code, 200)

        history = response.get_json()["history"]
        self.assertIn(
            {"date": "2026-05-01", "price_ty": 2.0},
            [{"date": row["date"], "price_ty": row["price_ty"]} for row in history],
        )
        self.assertIn(
            {"date": "2026-05-03", "price_ty": 1.95},
            [{"date": row["date"], "price_ty": row["price_ty"]} for row in history],
        )

    def test_lot_history_filters_conflicting_road_code_child(self):
        from db.connection import get_conn

        with get_conn() as conn:
            dx013_id = self._insert_listing(
                conn,
                source_id=f"fb-dx013-{self.token}",
                url=f"{self.url_prefix}/fb-dx013",
                title="DX013 Phu My",
                ward="Phu My",
                area_m2=150,
                frontage_m=5,
                depth_m=30,
                price_ty=3.9,
                price_per_m2=26,
                description=(
                    "Can ban lo dat mat tien Dx 013 duong nhua 8m thong, "
                    "cach cho Phu My 300m. Dien tich 5x30 tho cu 60m."
                ),
                posted_at="2026-06-02",
            )
            dx20_id = self._insert_listing(
                conn,
                source_id=f"fb-dx20-{self.token}",
                url=f"{self.url_prefix}/fb-dx20",
                title="DX20 Phu My",
                ward="Phu My",
                area_m2=150,
                frontage_m=5,
                depth_m=30,
                price_ty=3.3,
                price_per_m2=22,
                description=(
                    "Giap chu Dx20 Phu My duong nhua thong suot oto ne nhau, "
                    "sat ben cho Phu My. Dien tich 5x30, tho cu 60m, gia 3ty3."
                ),
                possibly_duplicate=1,
                duplicate_of_id=dx013_id,
                posted_at="2026-01-01",
            )

        response = self.client.get(f"/api/history/{dx013_id}")
        self.assertEqual(response.status_code, 200)
        ids = [row["id"] for row in response.get_json()["lot_history"]]

        self.assertIn(dx013_id, ids)
        self.assertNotIn(dx20_id, ids)

    def test_lot_history_filters_same_road_different_area_when_price_is_different(self):
        from db.connection import get_conn

        with get_conn() as conn:
            large_lot_id = self._insert_listing(
                conn,
                source_id=f"fb-dx90-large-{self.token}",
                url=f"{self.url_prefix}/fb-dx90-large",
                title="DX90 large lot",
                ward="Hiệp An",
                area_m2=461.5,
                frontage_m=10,
                depth_m=46,
                price_ty=5.5,
                price_per_m2=11.92,
                description=(
                    "Đất mặt tiền DX090 Hiệp An gần chợ Bưng Cầu. "
                    "Diện tích 10 x 46 = 461,5m2, thổ cư 120m2."
                ),
                posted_at="2026-06-03",
            )
            small_lot_id = self._insert_listing(
                conn,
                source_id=f"fb-dx90-small-{self.token}",
                url=f"{self.url_prefix}/fb-dx90-small",
                title="DX90 small lot",
                ward="Hiệp An",
                area_m2=125.0,
                frontage_m=5,
                depth_m=25,
                price_ty=2.4,
                price_per_m2=19.2,
                description=(
                    "Đất mặt tiền DX90 Hiệp An, 1 xẹt Phan Đăng Lưu. "
                    "Diện tích 5 x 25m, thổ cư 60m2."
                ),
                possibly_duplicate=1,
                duplicate_of_id=large_lot_id,
                posted_at="2026-04-09",
            )

        response = self.client.get(f"/api/history/{large_lot_id}")
        self.assertEqual(response.status_code, 200)
        ids = [row["id"] for row in response.get_json()["lot_history"]]

        self.assertIn(large_lot_id, ids)
        self.assertNotIn(small_lot_id, ids)

    def test_lot_history_includes_linked_higher_price_drop_when_land_subtype_changes(self):
        from db.connection import get_conn

        with get_conn() as conn:
            current_id = self._insert_listing(
                conn,
                source_id=f"fb-1212-current-{self.token}",
                url=f"{self.url_prefix}/fb-1212-current",
                title="Tan An garden lot current",
                ward="Tan An",
                area_m2=1212.0,
                property_type="dat_nen",
                price_ty=2.9,
                price_per_m2=2.39,
                price_first_ty=3.5,
                price_dropped=1,
                price_drop_pct=17.14,
                description=(
                    "Ban dat phuong Tan An lam vuon gia tot duong ba gac. "
                    "Dt 1.212 m2, tc 140, gia 2ty9."
                ),
                posted_at="2025-07-22",
            )
            old_id = self._insert_listing(
                conn,
                source_id=f"fb-1212-old-{self.token}",
                url=f"{self.url_prefix}/fb-1212-old",
                title="Tan An 1212 old asking price",
                ward="Tan An",
                area_m2=1212.5,
                property_type="dat_nen",
                price_ty=3.5,
                price_per_m2=2.89,
                price_first_ty=3.5,
                possibly_duplicate=1,
                duplicate_of_id=current_id,
                description=(
                    "Sau cho Ben The nhanh Dx126 cach Huynh Thi Hieu 200m. "
                    "Dt 1212,5m2, tho cu 140m2, gia 3ty500."
                ),
                posted_at="2024-09-07",
            )

        response = self.client.get(f"/api/history/{current_id}")
        self.assertEqual(response.status_code, 200)
        lot_history = response.get_json()["lot_history"]
        ids = [row["id"] for row in lot_history]

        self.assertIn(old_id, ids)
        self.assertIn(current_id, ids)

    def test_lot_history_includes_linked_higher_price_drop_when_house_subtype_changes(self):
        from db.connection import get_conn

        with get_conn() as conn:
            current_id = self._insert_listing(
                conn,
                source_id=f"fb-house-current-{self.token}",
                url=f"{self.url_prefix}/fb-house-current",
                title="Dinh Hoa house current",
                ward="Dinh Hoa",
                area_m2=114.0,
                frontage_m=9.0,
                depth_m=12.6,
                property_type="nha_dat",
                price_ty=1.5,
                price_per_m2=13.23,
                price_first_ty=1.58,
                price_dropped=1,
                price_drop_pct=5.06,
                description=(
                    "Ban nha cap 4 Dinh Hoa 9m x 12,6m tho cu 60m2, "
                    "2 phong ngu, bep va phong tro cho thue. Gia ha con 1ty500."
                ),
                posted_at="2026-04-10",
            )
            old_id = self._insert_listing(
                conn,
                source_id=f"fb-house-old-{self.token}",
                url=f"{self.url_prefix}/fb-house-old",
                title="Dinh Hoa house old asking price",
                ward="Dinh Hoa",
                area_m2=113.4,
                frontage_m=9.0,
                depth_m=12.6,
                property_type="nha_tro",
                price_ty=1.58,
                price_per_m2=13.93,
                price_first_ty=1.58,
                possibly_duplicate=1,
                duplicate_of_id=current_id,
                description=(
                    "Can tien ban gap nha cap 4 Dinh Hoa 9m x 12,6m, "
                    "2 phong ngu va 2 phong tro cho thue. Gia 1ty580."
                ),
                posted_at="2026-03-18",
            )

        response = self.client.get(f"/api/history/{current_id}")
        self.assertEqual(response.status_code, 200)
        ids = [row["id"] for row in response.get_json()["lot_history"]]

        self.assertIn(old_id, ids)
        self.assertIn(current_id, ids)


if __name__ == "__main__":
    unittest.main()
