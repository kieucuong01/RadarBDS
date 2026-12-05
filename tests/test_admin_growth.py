import json
import sys
import unittest
import uuid
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class AdminGrowthTest(unittest.TestCase):
    anchor = "2097-07-14"
    current_at = "2097-07-14T02:00:00"
    previous_at = "2097-07-13T02:00:00"

    def setUp(self):
        from auth.core import SESSION_COOKIE_NAME
        from db.connection import get_conn
        import app as app_module

        self.token = uuid.uuid4().hex
        self.admin_identifier = f"growth-admin-{self.token}@example.test"
        self.session_token = f"growth-session-{self.token}"
        self.listing_ids = []
        self.user_ids = []
        self.extra_session_tokens = []
        app_module.clear_admin_read_cache("growth")

        with get_conn() as conn:
            admin = conn.execute(
                """
                INSERT INTO users (identifier, identifier_type, password_hash, tier, created_at)
                VALUES (?, 'email', 'hash', 'admin', '2020-01-01T00:00:00')
                """,
                (self.admin_identifier,),
            )
            self.admin_id = admin.lastrowid
            conn.execute(
                """
                INSERT INTO user_sessions (token, user_id, expires_at)
                VALUES (?, ?, '2099-01-01T00:00:00')
                """,
                (self.session_token, self.admin_id),
            )

        self.client = app_module.app.test_client()
        try:
            self.client.set_cookie(SESSION_COOKIE_NAME, self.session_token)
        except TypeError:
            self.client.set_cookie("localhost", SESSION_COOKIE_NAME, self.session_token)

    def tearDown(self):
        from db.connection import get_conn
        import app as app_module

        with get_conn() as conn:
            conn.execute("DELETE FROM lead_captures WHERE note=?", (self.token,))
            for token in self.extra_session_tokens:
                conn.execute("DELETE FROM user_sessions WHERE token=?", (token,))
            if self.user_ids:
                placeholders = ",".join("?" * len(self.user_ids))
                conn.execute(f"DELETE FROM user_audit_log WHERE user_id IN ({placeholders})", self.user_ids)
                conn.execute(f"DELETE FROM users WHERE id IN ({placeholders})", self.user_ids)
            if self.listing_ids:
                placeholders = ",".join("?" * len(self.listing_ids))
                conn.execute(f"DELETE FROM valuation_results WHERE listing_id IN ({placeholders})", self.listing_ids)
                conn.execute(f"DELETE FROM price_history WHERE listing_id IN ({placeholders})", self.listing_ids)
                conn.execute(f"DELETE FROM listings WHERE id IN ({placeholders})", self.listing_ids)
            conn.execute("DELETE FROM raw_listings WHERE url LIKE ?", (f"https://growth-{self.token}.example/%",))
            conn.execute("DELETE FROM user_sessions WHERE token=?", (self.session_token,))
            conn.execute("DELETE FROM users WHERE id=?", (self.admin_id,))
        app_module.clear_admin_read_cache("growth")

    def _insert_listing(self, source, suffix, *, event_at=None, duplicate_of_id=None, signal=True):
        from db.connection import get_conn

        event_at = event_at or self.current_at
        url = f"https://growth-{self.token}.example/{source}/{suffix}"
        with get_conn() as conn:
            raw = conn.execute(
                """
                INSERT INTO raw_listings (source, source_id, url, raw_json, crawled_at)
                VALUES (?, ?, ?, '{}', ?)
                """,
                (source, f"{source}-{suffix}-{self.token}", f"{url}/raw", event_at),
            )
            listing = conn.execute(
                """
                INSERT INTO listings (
                    raw_id, source, source_id, url, title, price_ty, price_first_ty,
                    price_per_m2, area_m2, property_type, ward, crawled_at,
                    first_seen_at, duplicate_of_id, possibly_duplicate
                ) VALUES (?, ?, ?, ?, ?, 1.8, 2.0, 18.0, 100.0, 'dat_nen',
                          'Phú Mỹ', ?, ?, ?, ?)
                """,
                (
                    raw.lastrowid,
                    source,
                    f"{source}-{suffix}-{self.token}",
                    url,
                    suffix,
                    event_at,
                    event_at,
                    duplicate_of_id,
                    1 if duplicate_of_id else 0,
                ),
            )
            listing_id = listing.lastrowid
            conn.execute(
                """
                INSERT INTO valuation_results (
                    listing_id, fair_ppm2, actual_ppm2, mos_pct, is_signal,
                    source_quality_recheck, source_quality_flags, computed_at
                ) VALUES (?, 25.0, 18.0, 28.0, ?, 0, '', ?)
                """,
                (listing_id, 1 if signal else 0, event_at),
            )
        self.listing_ids.append(listing_id)
        return listing_id

    def _insert_price_drop(self, listing_id, at):
        from db.connection import get_conn

        with get_conn() as conn:
            conn.execute(
                "INSERT INTO price_history (listing_id, price_ty, recorded_at) VALUES (?, 2.0, ?)",
                (listing_id, at.replace("02:00:00", "01:00:00")),
            )
            conn.execute(
                "INSERT INTO price_history (listing_id, price_ty, recorded_at) VALUES (?, 1.8, ?)",
                (listing_id, at.replace("02:00:00", "03:00:00")),
            )
            conn.execute(
                "INSERT INTO price_history (listing_id, price_ty, recorded_at) VALUES (?, 1.7, ?)",
                (listing_id, at.replace("02:00:00", "04:00:00")),
            )

    def _insert_user(self, suffix, tier="free", *, active=True):
        from db.connection import get_conn

        identifier = f"growth-{suffix}-{self.token}@example.test"
        with get_conn() as conn:
            user = conn.execute(
                """
                INSERT INTO users (identifier, identifier_type, password_hash, tier, created_at)
                VALUES (?, 'email', 'hash', ?, ?)
                """,
                (identifier, tier, self.current_at),
            )
            user_id = user.lastrowid
            if active:
                conn.execute(
                    """
                    INSERT INTO user_audit_log (user_id, tier, action, created_at)
                    VALUES (?, ?, 'dashboard_viewed', ?)
                    """,
                    (user_id, tier, self.current_at),
                )
        self.user_ids.append(user_id)
        return user_id

    def _seed_growth_data(self):
        from db.connection import get_conn

        facebook = self._insert_listing("facebook", "facebook-canonical")
        self._insert_listing("facebook", "facebook-repost", duplicate_of_id=facebook)
        guland = self._insert_listing("guland", "guland-canonical")
        self._insert_listing("batdongsan", "legacy-canonical")
        self._insert_listing("facebook", "previous", event_at=self.previous_at)
        self._insert_price_drop(facebook, self.current_at)
        self._insert_price_drop(guland, self.current_at)

        regular_user = self._insert_user("regular")
        self._insert_user("audit-admin", tier="admin")

        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO lead_captures (
                    created_at, listing_id, listing_url, zalo_phone, source_context,
                    note, status, user_id, tier, urgency
                ) VALUES (?, ?, '', '0900000001', 'card_signal', ?, 'deposit', ?, 'free', 'standard')
                """,
                (self.current_at, facebook, self.token, regular_user),
            )
            conn.execute(
                """
                INSERT INTO lead_captures (
                    created_at, listing_id, listing_url, zalo_phone, source_context,
                    note, status, tier, urgency
                ) VALUES (?, ?, '', '0900000002', 'card_signal', ?, 'new', 'guest', 'guest')
                """,
                (self.current_at, guland, self.token),
            )
            conn.execute(
                """
                INSERT INTO lead_captures (
                    created_at, listing_id, listing_url, zalo_phone, source_context,
                    note, status, tier, urgency
                ) VALUES (?, NULL, '', '0900000003', 'card_signal', ?, 'new', 'guest', 'guest')
                """,
                (self.current_at, self.token),
            )

    def _seed_marketing_data(self):
        from db.connection import get_conn

        user_id = self._insert_user("marketing", active=False)
        campaign_path = f"/campaign-{self.token}"
        campaign = {
            "utm_source": "facebook",
            "utm_medium": "social",
            "utm_campaign": "ward_launch",
        }
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO user_audit_log (user_id, tier, action, context, created_at)
                VALUES (?, 'free', 'seo_landing_viewed', ?, ?)
                """,
                (
                    user_id,
                    json.dumps(
                        {"path": campaign_path, "channel": "social", **campaign}
                    ),
                    self.current_at,
                ),
            )
            conn.execute(
                """
                INSERT INTO user_audit_log (user_id, tier, action, context, created_at)
                VALUES (?, 'free', 'cta_clicked', ?, ?)
                """,
                (
                    user_id,
                    json.dumps(
                        {
                            "cta_name": "signal_contact",
                            "destination": "/?tab=signals",
                            **campaign,
                        }
                    ),
                    self.current_at,
                ),
            )
            conn.execute(
                """
                INSERT INTO user_audit_log (user_id, tier, action, context, created_at)
                VALUES (?, 'free', 'lead_capture_submit', ?, ?)
                """,
                (
                    user_id,
                    json.dumps({"page_path": campaign_path, **campaign}),
                    self.current_at,
                ),
            )
            conn.execute(
                """
                INSERT INTO user_audit_log (user_id, tier, action, context, created_at)
                VALUES (?, 'free', 'cta_clicked', '{malformed-json', ?)
                """,
                (user_id, self.current_at),
            )
            conn.execute(
                """
                INSERT INTO lead_captures (
                    created_at, listing_id, listing_url, zalo_phone, source_context,
                    note, status, tier, urgency
                ) VALUES (?, NULL, ?, '0900000099', 'seo_report_lead', ?, 'new',
                          'guest', 'standard')
                """,
                (
                    self.current_at,
                    (
                        f"https://radarbds.vn{campaign_path}?utm_source=facebook"
                        "&utm_medium=social&utm_campaign=ward_launch"
                    ),
                    self.token,
                ),
            )

    def test_behavior_counts_real_return_days_and_excludes_admin(self):
        from datetime import datetime
        from db.connection import get_conn
        from services.admin_behavior import build_behavior
        from services.admin_growth import LOCAL_TZ

        self.current_at = "2097-08-14T02:00:00"
        returning = self._insert_user("returning", active=False)
        self._insert_user("inactive", active=False)
        staff = self._insert_user("staff", tier="admin", active=False)
        with get_conn() as conn:
            for user, tier, at in (
                (returning, "free", "2097-08-14T02:00:00"),
                (returning, "free", "2097-08-14 17:00:00+00"),
                (returning, "free", "2097-08-21T02:00:00"),
                (staff, "admin", "2097-08-15T02:00:00"),
            ):
                conn.execute(
                    "INSERT INTO user_audit_log (user_id, tier, action, created_at) VALUES (?, ?, 'listing_map_opened', ?)",
                    (user, tier, at),
                )
            start = datetime(2097, 8, 14, tzinfo=LOCAL_TZ)
            end = datetime(2097, 8, 16, tzinfo=LOCAL_TZ)
            result = build_behavior(conn, start, end, start, today=datetime(2097, 8, 22).date())
            assert result["features"]["listing_map_opened"]["current"] == 2
            assert result["retention"]["d1"] == {"eligible": 2, "returned": 1}
            assert result["retention"]["d7"] == {"eligible": 2, "returned": 1}
            partial = build_behavior(conn, start, end, start, today=datetime(2097, 8, 15).date())
            assert partial["retention"]["d1"] == {"eligible": 0, "returned": 0}

    def test_payment_cohort_and_cash_received_use_different_dates(self):
        from datetime import datetime
        from db.connection import get_conn
        from services.admin_behavior import build_behavior
        from services.admin_growth import LOCAL_TZ

        start = datetime(2097, 9, 14, tzinfo=LOCAL_TZ)
        end = datetime(2097, 9, 15, tzinfo=LOCAL_TZ)
        with get_conn() as conn:
            conn.execute("""CREATE TEMP TABLE digital_product_orders (
                id bigint GENERATED ALWAYS AS IDENTITY,
                product_slug text, currency text, status text, created_at timestamptz,
                paid_at timestamptz, paid_amount integer
            ) ON COMMIT DROP""")
            conn.execute("""INSERT INTO digital_product_orders
                (product_slug, currency, status, created_at, paid_at, paid_amount) VALUES
                ('map', 'VND', 'paid', '2097-09-13 09:00+07', '2097-09-14 10:00+07', 99),
                ('map', 'VND', 'paid', '2097-09-14 09:00+07', '2097-09-15 10:00+07', 99),
                ('map', 'VND', 'pending', '2097-09-14 11:00+07', NULL, NULL),
                ('map', 'VND', 'expired', '2097-09-14 12:00+07', NULL, NULL)""")
            assert build_behavior(conn, start, end, start)["orders"] == [{
                "product_slug": "map", "currency": "VND", "created": 3,
                "converted": 1, "pending": 1, "unpaid_closed": 1, "paid": 1, "revenue": 99,
            }]

    def test_page_measurements_count_each_load_once_and_keep_scroll_denominator(self):
        from db.connection import get_conn
        from services.page_engagement import summarize_engagement

        with get_conn() as conn:
            conn.execute("""CREATE TEMP TABLE user_audit_log (
                id bigint GENERATED ALWAYS AS IDENTITY,
                action text, context text, created_at text
            ) ON COMMIT DROP""")
            for view, seconds, depth, closed, at in (
                ("a", 0, 0, False, "2097-09-14 03:00:00+00"),
                ("a", 42, 75, True, "2097-09-14 03:01:00+00"),
                ("b", 8, 25, True, "2097-09-14 04:00:00+00"),
                ("c", 0, -1, False, "2097-09-14 05:00:00+00"),
                ("d", 40, 90, True, "2097-09-13T16:59:59"),
            ):
                conn.execute(
                    "INSERT INTO user_audit_log (action, context, created_at) VALUES ('page_engagement', ?, ?)",
                    (json.dumps({"path": "/tin-tuc/maps", "view": view * 32,
                                 "seconds": seconds, "depth": depth, "closed": closed}), at),
                )
            assert summarize_engagement(conn, "2097-09-13T17:00:00", "2097-09-14T17:00:00") == [{
                "path": "/tin-tuc/maps", "views": 3, "avg_seconds": 17,
                "completed": 2, "short": 1, "scroll_views": 2,
                "reached_25": 2, "reached_50": 1, "reached_75": 1, "reached_90": 0,
            }]

    def test_growth_endpoint_requires_admin(self):
        client = self.client.application.test_client()

        response = client.get(f"/admin/api/growth?period=day&anchor={self.anchor}")

        self.assertEqual(response.status_code, 403)

    def test_daily_traffic_and_ordered_planning_funnel(self):
        from db.connection import get_conn
        from services.page_engagement import summarize_planning_funnel, summarize_traffic, summarize_ward_lookup

        with get_conn() as conn:
            conn.execute("""CREATE TEMP TABLE user_audit_log (
                id bigint GENERATED ALWAYS AS IDENTITY, action text, context text, created_at text
            ) ON COMMIT DROP""")
            def sample(at, view, step=None, **extra):
                conn.execute(
                    "INSERT INTO user_audit_log (action, context, created_at) VALUES ('page_engagement', ?, ?)",
                    (json.dumps({"path": "/tin-tuc/maps" if view != "b" else "/", "view": view * 32,
                                 "seconds": 0, "depth": -1, "closed": False, "session": "a" * 32,
                                 "step": step, **extra}), at),
                )
            sample("2020-01-01T16:59:55", "z")
            sample("2020-01-01T17:00:10", "z", seconds=15, closed=True)
            sample("2020-01-01T18:00:00", "a", "planning_entry", session_start=True)
            sample("2020-01-01T18:00:01", "b", "lookup_result")
            sample("2020-01-01T18:00:03", "a", "map_click")
            sample("2020-01-01T18:00:04", "b", "map_ready")
            sample("2020-01-01T18:00:05", "b", "lookup_start")
            sample("2020-01-01T18:00:06", "b", "lookup_empty")
            previous, start, end = "2019-12-31T17:00:00", "2020-01-01T17:00:00", "2020-01-02T17:00:00"
            traffic = summarize_traffic(conn, previous, start, end)
            assert traffic["days"] == [{"day": "2020-01-02", "views": 2, "sessions": 1}]
            page = next(row for row in traffic["pages"] if row["path"] == "/tin-tuc/maps")
            assert (page["views"], page["previous_views"], page["completed"]) == (1, 1, 0)
            funnel = summarize_planning_funnel(conn, start, end)
            assert (funnel["entered"], funnel["clicked"], funnel["ready"], funnel["searched"]) == (1, 1, 1, 1)
            assert (funnel["result"], funnel["empty"]) == (0, 1)
            assert funnel["area_clicked"] == 0
            for offset, (page, step) in enumerate((
                ("/ban-do-di-an", "planning_entry"), ("/ban-do-di-an", "map_click"),
                ("/", "map_ready"), ("/", "lookup_start"), ("/", "lookup_result"),
            )):
                sample(f"2020-01-01T18:10:0{offset}", "c", step, path=page, session="c" * 32)
            sample("2020-01-01T18:11:00", "d", "planning_entry", path="/ban-do-ben-cat", session="d" * 32)
            area_funnel = summarize_planning_funnel(conn, start, end)
            assert (area_funnel["area_entered"], area_funnel["area_clicked"],
                    area_funnel["area_ready"], area_funnel["area_searched"], area_funnel["area_result"]) == (2, 1, 1, 1, 1)
            for step in ("ward_start", "ward_result", "ward_result", "ward_listings_click"):
                sample("2020-01-01T19:00:00", "w", step, path="/ban-do-thu-dau-mot")
            sample("2020-01-01T19:00:01", "v", "ward_start", path="/ban-do-thu-dau-mot", session="b" * 32)
            sample("2020-01-01T19:00:02", "b", "ward_result", session="b" * 32)
            assert summarize_ward_lookup(conn, start, end) == {
                "started": 2, "result": 1, "listings": 1, "planning": 0,
            }

    def test_growth_endpoint_rejects_authenticated_non_admin(self):
        from auth.core import SESSION_COOKIE_NAME
        from db.connection import get_conn

        user_id = self._insert_user("non-admin", active=False)
        token = f"growth-free-session-{self.token}"
        self.extra_session_tokens.append(token)
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO user_sessions (token, user_id, expires_at) VALUES (?, ?, '2099-01-01T00:00:00')",
                (token, user_id),
            )
        client = self.client.application.test_client()
        try:
            client.set_cookie(SESSION_COOKIE_NAME, token)
        except TypeError:
            client.set_cookie("localhost", SESSION_COOKIE_NAME, token)

        response = client.get(
            f"/admin/api/growth?period=day&anchor={self.anchor}"
        )

        self.assertEqual(response.status_code, 403)

    def test_growth_endpoint_validates_period_and_anchor(self):
        bad_period = self.client.get(f"/admin/api/growth?period=quarter&anchor={self.anchor}")
        bad_anchor = self.client.get("/admin/api/growth?period=day&anchor=14-07-2097")

        self.assertEqual(bad_period.status_code, 400)
        self.assertEqual(bad_period.get_json()["error"], "invalid_period")
        self.assertEqual(bad_anchor.status_code, 400)
        self.assertEqual(bad_anchor.get_json()["error"], "invalid_anchor")

    def test_growth_defaults_to_facebook_and_can_include_guland(self):
        self._seed_growth_data()

        facebook_response = self.client.get(
            f"/admin/api/growth?period=day&anchor={self.anchor}"
        )
        combined_response = self.client.get(
            f"/admin/api/growth?period=day&anchor={self.anchor}&include_guland=1"
        )

        self.assertEqual(facebook_response.status_code, 200)
        facebook = facebook_response.get_json()
        combined = combined_response.get_json()

        self.assertEqual(facebook["filters"]["sources"], ["facebook"])
        self.assertEqual(combined["filters"]["sources"], ["facebook", "guland"])
        self.assertEqual(facebook["summary"]["crawled"]["current"], 2)
        self.assertEqual(combined["summary"]["crawled"]["current"], 3)
        self.assertEqual(facebook["summary"]["signals"]["current"], 1)
        self.assertEqual(combined["summary"]["signals"]["current"], 2)
        self.assertEqual(facebook["summary"]["unique_lots"]["current"], 1)
        self.assertEqual(combined["summary"]["unique_lots"]["current"], 2)
        self.assertEqual(facebook["summary"]["price_drops"]["current"], 1)
        self.assertEqual(combined["summary"]["price_drops"]["current"], 2)
        self.assertEqual(facebook["summary"]["signups"]["current"], 2)
        self.assertEqual(combined["summary"]["signups"]["current"], 2)
        self.assertEqual(facebook["summary"]["leads"]["current"], 1)
        self.assertEqual(combined["summary"]["leads"]["current"], 2)
        self.assertEqual(facebook["summary"]["leads"]["unattributed_current"], 1)
        self.assertEqual(facebook["ratios"]["signal_yield_pct"], 50.0)
        self.assertEqual(facebook["ratios"]["unique_lot_yield_pct"], 50.0)
        self.assertEqual(facebook["ratios"]["active_users"], 1)
        self.assertEqual(facebook["ratios"]["lead_to_deposit_pct"], 100.0)
        self.assertEqual(combined["ratios"]["lead_to_deposit_pct"], 50.0)
        self.assertEqual(len(facebook["series"]), 24)
        self.assertEqual(sum(row["price_drops"] for row in facebook["series"]), 1)

    def test_growth_endpoint_exposes_marketing_independent_of_listing_source_toggle(self):
        self._seed_marketing_data()

        facebook = self.client.get(
            f"/admin/api/growth?period=day&anchor={self.anchor}"
        ).get_json()
        combined = self.client.get(
            f"/admin/api/growth?period=day&anchor={self.anchor}&include_guland=1"
        ).get_json()

        self.assertEqual(facebook["marketing"], combined["marketing"])
        marketing = facebook["marketing"]
        social = next(
            row for row in marketing["channels"] if row["channel"] == "social"
        )
        self.assertEqual(social["current_views"], 1)
        self.assertEqual(marketing["coverage"]["event_count"], 1)
        self.assertEqual(
            marketing["directly_attributed"]["lead_events_current"],
            1,
        )
        self.assertEqual(
            marketing["directly_attributed"]["lead_rows_current"],
            1,
        )
        self.assertEqual(marketing["unattributed"]["lead_rows_current"], 0)


if __name__ == "__main__":
    unittest.main()
