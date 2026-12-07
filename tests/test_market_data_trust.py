import sys
import sqlite3
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def test_price_drop_detection_preserves_bait_guard_and_clears_stale_drop():
    from analytics.market_trend import detect_price_drops

    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    conn.execute('''CREATE TABLE listings (
        id INTEGER, price_ty REAL, price_first_ty REAL, price_dropped INTEGER,
        price_drop_pct REAL, suspicious_bait INTEGER, probably_sold INTEGER)''')
    conn.executemany('INSERT INTO listings VALUES (?, ?, ?, ?, ?, ?, 0)', [
        (1, 0.56, 2.56, 1, 78.12, 1), (2, 1.8, 2, 0, None, 0),
        (3, 2, 2, 1, 10, 0), (4, 1.8, 2, 0, None, 1),
    ])
    assert detect_price_drops(conn) == 1
    rows = {r['id']: dict(r) for r in conn.execute('SELECT * FROM listings')}
    assert (rows[1]['price_dropped'], rows[1]['price_drop_pct'], rows[1]['suspicious_bait']) == (0, None, 1)
    assert rows[2]['price_dropped'] == 1
    assert rows[3]['price_dropped'] == 0
    assert rows[4]['price_dropped'] == 0


def test_listing_bait_guard_reaches_signals_and_notifications():
    from services.market_data import _signal_listing_data_sql
    from services.signal_quality import actionable_listing_sql
    from services.signal_read_model import build_signal_read_model_filters

    assert 'suspicious_bait' in _signal_listing_data_sql('l')
    assert 'suspicious_bait' in actionable_listing_sql('l')
    assert 'NOT rm.suspicious_bait' in build_signal_read_model_filters()[0]


def test_signal_score_sort_does_not_prioritize_image_legal_trust_while_disabled():
    from services.market_data import _signal_sort_sql

    sql = _signal_sort_sql("score_desc")

    assert "signal_score" in sql
    assert "trust_score" not in sql
    assert "trust_tier" not in sql
    assert "has_legal_doc" not in sql
    assert "ocr_extracted" not in sql
    assert "legal_verified_signal" not in sql


def test_fatal_quality_flag_is_not_actionable_but_low_confidence_remains_visible():
    from services.signal_quality import is_actionable_signal

    fatal = {
        "is_signal": 1,
        "source_quality_recheck": 1,
        "source_quality_flags": "ambiguous_price_text",
    }
    low_confidence = {
        "is_signal": 1,
        "source_quality_recheck": 1,
        "source_quality_flags": "low_segment_confidence",
    }

    assert is_actionable_signal(fatal) is False
    assert is_actionable_signal(low_confidence) is True


def test_recheck_metadata_and_retired_guland_strength_flags_do_not_block_signal():
    from services.signal_quality import is_actionable_signal

    bare_recheck = {
        "is_signal": 1,
        "source_quality_recheck": 1,
        "source_quality_flags": "",
    }
    retired_strength_flags = {
        "is_signal": 1,
        "source_quality_recheck": 1,
        "source_quality_flags": (
            "guland_weak_signal,guland_user_facing_risk,"
            "guland_cluster_flood"
        ),
    }

    assert is_actionable_signal(bare_recheck) is True
    assert is_actionable_signal(retired_strength_flags) is True


def test_actionable_sql_blocks_only_explicit_hard_quality_flags():
    from services.signal_quality import actionable_signal_sql

    sql = actionable_signal_sql("v")

    assert "ambiguous_price_text" in sql
    assert "review_bad_extraction" in sql
    assert "source_quality_recheck" not in sql
    assert "guland_weak_signal" not in sql
    assert "guland_user_facing_risk" not in sql
    assert "guland_cluster_flood" not in sql
