import json
import os
from datetime import datetime

os.environ["DRY_RUN"] = "1"
import publish  # noqa: E402

TZ = publish.TZ


def items():
    return json.loads(publish.MANIFEST.read_text(encoding="utf-8"))


def test_manifest_has_90_posts_three_per_day():
    m = items()
    assert len(m) == 90
    days = {}
    for it in m:
        days.setdefault(it["date"], []).append(it["time"])
    assert len(days) == 30 and all(sorted(v) == ["10:00", "15:00", "20:00"] for v in days.values())


def test_every_post_has_files_and_x_text_fits():
    for it in items():
        d = publish.ROOT / it["dir"]
        assert (d / "aciklama.txt").exists() and (d / "tiktok.json").exists()
        assert len((d / "x.txt").read_text(encoding="utf-8")) <= 280
        assert 3 <= len(it["images"]) <= 10 and all((publish.ROOT / p).exists() for p in it["images"])
        assert (publish.ROOT / it["story"]).exists()


def test_due_window_picks_only_current_slot():
    m = items()
    now = datetime(2026, 11, 28, 10, 20, tzinfo=TZ)
    due = publish.due_items(now, m, {})
    assert [(x["date"], x["time"]) for x in due] == [("2026-11-28", "10:00")]
    assert publish.due_items(datetime(2026, 11, 28, 9, 59, tzinfo=TZ), m, {}) == []


def test_late_run_still_catches_slot_within_window():
    due = publish.due_items(datetime(2026, 11, 28, 13, 30, tzinfo=TZ), items(), {})
    assert ("2026-11-28", "10:00") in [(x["date"], x["time"]) for x in due]


def test_banned_words_blocked():
    import pytest
    with pytest.raises(ValueError):
        publish.safe("Avukatınız olarak kesin kazanırız")


def test_dry_run_does_not_write_state(tmp_path, monkeypatch):
    monkeypatch.setattr(publish, "STATE", tmp_path / "s.json")
    assert publish.run(datetime(2026, 11, 28, 15, 5, tzinfo=TZ)) == 0
    assert not (tmp_path / "s.json").exists()
