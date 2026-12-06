from cleansing.dedup import _write_duplicate_targets
from db.connection import get_conn


def test_duplicate_target_update_clears_stale_flags_without_rewriting_unchanged_rows():
    with get_conn() as conn:
        conn.execute("""
            CREATE TEMP TABLE listings (
                id bigint PRIMARY KEY,
                possibly_duplicate integer,
                duplicate_of_id bigint
            ) ON COMMIT DROP
        """)
        conn.execute("""
            INSERT INTO listings VALUES
                (1, 0, NULL), (2, 1, 1), (3, 1, 1), (4, 0, NULL), (5, NULL, NULL)
        """)
        before = conn.execute("SELECT ctid::text FROM listings WHERE id = 2").fetchone()[0]
        _write_duplicate_targets(conn, {2: 1, 4: 1})
        rows = conn.execute("""
            SELECT id, possibly_duplicate, duplicate_of_id, ctid::text FROM listings ORDER BY id
        """).fetchall()
        assert [tuple(r[i] for i in range(3)) for r in rows] == [
            (1, 0, None), (2, 1, 1), (3, 0, None), (4, 1, 1), (5, 0, None),
        ]
        assert rows[1][3] == before

        _write_duplicate_targets(conn, {})
        assert conn.execute("SELECT COUNT(*) FROM listings WHERE possibly_duplicate <> 0").fetchone()[0] == 0
