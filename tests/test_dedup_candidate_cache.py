from cleansing import dedup


def test_cache_recompares_changed_rows_and_splits_a_group_when_bridge_is_removed(tmp_path, monkeypatch):
    cache = tmp_path / "matches.json"
    rows = [
        {"id": i, "crawled_at": "2026-12-05", "match_value": value}
        for i, value in enumerate([1, 2, 3, 9], start=1)
    ]
    calls = []

    def matches(left, right):
        calls.append((left["id"], right["id"]))
        return right["match_value"] - left["match_value"] == 1

    monkeypatch.setattr(dedup, "_candidate_keys", lambda _row: {("test",)})
    monkeypatch.setattr(dedup, "_is_duplicate", matches)

    assert dedup._duplicate_components(rows, cache) == [[0, 1, 2]]
    assert len(calls) == 6
    calls.clear()
    assert dedup._duplicate_components(rows, cache) == [[0, 1, 2]]
    assert calls == []

    rows[3] = {**rows[3], "match_value": 4}
    assert dedup._duplicate_components(rows, cache) == [[0, 1, 2, 3]]
    assert calls == [(1, 4), (2, 4), (3, 4)]
    assert dedup._duplicate_components(rows[::2], cache) == []


def test_cache_preserves_pair_order_for_equal_crawl_times_and_recovers_from_corruption(tmp_path, monkeypatch):
    cache = tmp_path / "matches.json"
    rows = [{"id": 1, "crawled_at": None}, {"id": 2, "crawled_at": None}]
    monkeypatch.setattr(dedup, "_candidate_keys", lambda _row: {("test",)})
    monkeypatch.setattr(dedup, "_is_duplicate", lambda left, right: left["id"] < right["id"])

    assert dedup._duplicate_components(rows, cache) == [[0, 1]]
    assert dedup._duplicate_components(rows[::-1], cache) == []

    cache.write_text("unfinished cache", encoding="utf-8")
    assert dedup._duplicate_components(rows, cache) == [[0, 1]]
