import datetime as dt
import json

from scripts import live_report as lr


def health(stage):
    return {"diag": {"smoke": {"stage": stage}}}


def test_waits_until_the_check_is_done():
    answers = iter([health("waiting"), {"error": "timeout"}, health("checking"), health("done")])
    naps = []
    assert lr.wait_for_check("x", fetch=lambda *_: next(answers), sleep=naps.append, clock=lambda: 0) == "done"
    assert len(naps) == 3


def test_stops_waiting_at_the_limit():
    t = iter([0, 10, lr.WAIT_S + 1])
    assert lr.wait_for_check("x", fetch=lambda *_: health("checking"), sleep=lambda _: None, clock=lambda: next(t)) == "checking"


def test_only_a_complete_live_check_is_saved():
    live = {"generated_at": "2026-12-28T00:00:00+00:00", "environment": "srv-1 · yt-dlp 2026.12.12",
            "platforms": [{"key": "tiktok", "name": "TikTok", "status": "verified", "passed": 2, "total": 2, "note": "", "checked_at": "t"}]}
    s = lr.saved_status(live)
    assert s["platforms"]["tiktok"]["passed"] == 2 and "yt-dlp 2026.12.12" in s["environment"] and "srv-1" not in s["environment"]
    assert lr.saved_status({**live, "environment": "srv-1 · yt-dlp 1 · check in progress"}) is None
    assert lr.saved_status({**live, "environment": s["environment"]}) is None
    assert lr.saved_status({"error": "timeout"}) is None


def test_check_is_due_once_a_day(tmp_path):
    p = tmp_path / "s.json"
    assert lr.check_due(str(p))
    for hours, due in ((2, False), (21, True)):
        p.write_text(json.dumps({"generated_at": (lr.now() - dt.timedelta(hours=hours)).isoformat()}))
        assert lr.check_due(str(p)) is due
