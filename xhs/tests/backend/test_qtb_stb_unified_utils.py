from __future__ import annotations

from datetime import datetime, timezone

from bson import ObjectId

from backend.app.qtb.stb.routers.unified import (
    MAX_BATCH_SIZE,
    build_daily_series,
    filter_valid_object_ids,
    map_album_stats,
    normalize_album_ids,
    normalize_positive_int_ids,
    parse_days,
    summarize_album_views,
)


def _dt(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def test_parse_days_only_accepts_7_or_30():
    assert parse_days(None) == 7
    assert parse_days("") == 7
    assert parse_days("7") == 7
    assert parse_days(30) == 30
    assert parse_days("30") == 30
    assert parse_days("14") is None
    assert parse_days("abc") is None
    assert parse_days("0") is None


def test_normalize_positive_int_ids_validates():
    assert normalize_positive_int_ids([1, 2, 3]) == (True, [1, 2, 3])
    assert normalize_positive_int_ids([]) == (True, [])

    assert normalize_positive_int_ids("1,2")[0] is False
    assert normalize_positive_int_ids([0])[0] is False
    assert normalize_positive_int_ids([-1])[0] is False
    assert normalize_positive_int_ids([1.5])[0] is False
    assert normalize_positive_int_ids(["1"])[0] is False

    too_many = list(range(1, MAX_BATCH_SIZE + 2))
    assert normalize_positive_int_ids(too_many)[0] is False


def test_normalize_album_ids_validates():
    assert normalize_album_ids(["a", " b "]) == (True, ["a", "b"])
    assert normalize_album_ids([]) == (True, [])

    assert normalize_album_ids("abc")[0] is False
    assert normalize_album_ids([""])[0] is False
    assert normalize_album_ids(["   "])[0] is False
    assert normalize_album_ids([1])[0] is False

    too_many = [str(i) for i in range(MAX_BATCH_SIZE + 1)]
    assert normalize_album_ids(too_many)[0] is False


def test_filter_valid_object_ids_skips_invalid():
    valid = "507f1f77bcf86cd799439011"
    result = filter_valid_object_ids([valid, "not-an-id", "", "123"])
    assert len(result) == 1
    assert str(result[0]) == valid


def test_build_daily_series_zero_fills_and_sums():
    keys = ["2026-10-25", "2026-10-26", "2026-10-27"]
    rows = [
        {"day": "2026-10-25", "images": 2},
        {"day": "2026-10-27", "images": 5},
        {"day": "2026-09-01", "images": 99},
    ]
    assert build_daily_series(keys, rows) == [
        {"day": "2026-10-25", "images": 2},
        {"day": "2026-10-26", "images": 0},
        {"day": "2026-10-27", "images": 5},
    ]
    assert build_daily_series(keys, []) == [
        {"day": "2026-10-25", "images": 0},
        {"day": "2026-10-26", "images": 0},
        {"day": "2026-10-27", "images": 0},
    ]


def test_summarize_album_views_groups_and_dedups_days():
    rows = [
        {"linkId": 11, "dateKey": "2026-10-26", "count": 2,
         "firstAt": _dt("2026-10-26T01:00:00Z"), "lastAt": _dt("2026-10-26T03:00:00Z")},
        {"linkId": 11, "dateKey": "2026-10-26", "count": 3,
         "firstAt": _dt("2026-10-26T00:30:00Z"), "lastAt": _dt("2026-10-26T04:00:00Z")},
        {"linkId": 11, "dateKey": "2026-10-27", "count": 1,
         "firstAt": _dt("2026-10-27T01:00:00Z"), "lastAt": _dt("2026-10-27T02:00:00Z")},
        {"linkId": 22, "dateKey": "2026-10-27", "count": 4,
         "firstAt": _dt("2026-10-27T05:00:00Z"), "lastAt": _dt("2026-10-27T05:00:00Z")},
    ]
    items = summarize_album_views(rows)
    assert len(items) == 2

    first = next(i for i in items if i["linkId"] == 11)
    assert first["count"] == 6
    assert first["days"] == 2
    assert first["dateKeys"] == ["2026-10-26", "2026-10-27"]
    assert first["firstAt"].startswith("2026-10-26T00:30:00")
    assert first["lastAt"].startswith("2026-10-27T02:00:00")

    second = next(i for i in items if i["linkId"] == 22)
    assert second["count"] == 4
    assert second["days"] == 1


def test_summarize_album_views_fixes_inverted_times():
    items = summarize_album_views([
        {"linkId": 33, "dateKey": "2026-10-24", "count": 1,
         "firstAt": _dt("2026-10-24T11:55:20.594Z"), "lastAt": _dt("2026-10-24T11:55:20.593Z")},
    ])
    assert items[0]["firstAt"].startswith("2026-10-24T11:55:20.593")
    assert items[0]["lastAt"].startswith("2026-10-24T11:55:20.594")


def test_summarize_album_views_handles_empty_and_invalid():
    assert summarize_album_views([]) == []
    assert summarize_album_views([{"linkId": "bad", "count": 1}]) == []


def test_map_album_stats_maps_counts():
    albums = [
        {"_id": ObjectId("507f1f77bcf86cd799439011"), "viewCount": 10, "followerCount": 3},
        {"_id": ObjectId("507f1f77bcf86cd799439012")},
    ]
    count_rows = [{"albumId": "507f1f77bcf86cd799439011", "imageCount": 7}]
    items = map_album_stats(albums, count_rows)

    assert len(items) == 2
    assert items[0] == {
        "albumId": "507f1f77bcf86cd799439011",
        "viewCount": 10,
        "followerCount": 3,
        "imageCount": 7,
    }
    assert items[1] == {
        "albumId": "507f1f77bcf86cd799439012",
        "viewCount": 0,
        "followerCount": 0,
        "imageCount": 0,
    }