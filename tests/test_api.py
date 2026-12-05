from datetime import datetime, time, timedelta

import pytest

from nudge.api import Api, is_junk_transcript, item_view
from nudge.models import Banner, Parsed, Recurrence, Reminder
from nudge.store import Store

NOW = datetime(2026, 12, 1, 10, 0)  # Tuesday


class FakeRecorder:
    def __init__(self, fail=False):
        self.fail, self.recording, self.kept = fail, False, b""

    def start(self):
        if self.fail:
            raise RuntimeError("No microphone")
        self.recording = True
        self.kept = b"audio"

    def stop(self):
        self.recording = False
        return self.kept


class FakeTranscriber:
    def __init__(self, text="", boom=False):
        self.text, self.boom = text, boom

    def transcribe(self, audio):
        if self.boom:
            raise ValueError("x")
        return self.text


class FakeScheduler:
    def __init__(self):
        self.current, self.actions, self.closed = None, 0, 0

    def on_user_action(self):
        self.actions += 1

    def banner_closed(self, banner=None):
        self.closed += 1


def make(tmp_path, text="", fail=False, boom=False):
    store = Store(tmp_path / "d.json")
    sched = FakeScheduler()
    api = Api(store, sched, FakeRecorder(fail), FakeTranscriber(text, boom), clock=lambda: NOW)
    api.calls = []
    api.on_change = lambda: api.calls.append("change")
    api.on_banner_action = lambda a: api.calls.append(a)
    return api


def test_junk_transcripts():
    for t in ["", "  ", ".", "Thank you.", "you", " Thanks for watching! "]:
        assert is_junk_transcript(t)
    assert not is_junk_transcript("call mum")


def test_silent_recording_creates_nothing(tmp_path):
    api = make(tmp_path, "Thank you.")
    api.start_recording()
    assert api.stop_recording() == {"ok": False, "error": "Didn't catch that"}
    assert api._store.reminders == []


def test_recording_creates_parsed_item(tmp_path):
    api = make(tmp_path, "call the dentist at 3")
    api.start_recording()
    res = api.stop_recording()
    assert res["ok"] and api._store.get(res["id"]).due_at == datetime(2026, 12, 1, 15, 0)


def test_mic_missing(tmp_path):
    assert make(tmp_path, fail=True).start_recording() == {"ok": False, "error": "No microphone found"}


def test_stop_without_start_and_transcribe_failure(tmp_path):
    assert make(tmp_path).stop_recording() == {"ok": False, "error": "Not recording"}
    api = make(tmp_path, boom=True)
    api.start_recording()
    assert api.stop_recording() == {"ok": False, "error": "Transcription failed"}


def test_add_text_blank(tmp_path):
    assert make(tmp_path).add_text("  ") == {"ok": False, "error": "Empty reminder"}


def test_meta_labels():
    now = NOW
    assert item_view(Reminder("a", "x", now, due_at=datetime(2026, 12, 1, 8, 0)), now)["meta"] == "overdue 2h"
    assert item_view(Reminder("a", "x", now, due_at=datetime(2026, 12, 1, 9, 45)), now)["meta"] == "overdue 15m"
    assert item_view(Reminder("a", "x", now, due_at=datetime(2026, 12, 1, 15, 0)), now)["meta"] == "15:00"
    assert item_view(Reminder("a", "x", now, due_at=datetime(2026, 12, 2, 9, 0)), now)["meta"] == "tomorrow 09:00"
    assert item_view(Reminder("a", "x", now, due_at=datetime(2026, 12, 4, 9, 0)), now)["meta"] == "Fri 09:00"
    assert item_view(Reminder("a", "x", now, due_at=datetime(2026, 12, 20, 9, 0)), now)["meta"] == "Dec 20"
    assert item_view(Reminder("a", "x", now, recurrence=Recurrence("weekly", days=[0, 2])), now)["meta"] == "↻ Mon, Wed"
    assert item_view(Reminder("a", "x", now, recurrence=Recurrence("every_n_days", n=3)), now)["meta"] == "↻ every 3 days"
    assert item_view(Reminder("a", "x", now, due_at=datetime(2026, 12, 2, 9, 0),
                              recurrence=Recurrence("daily", time="09:00")), now)["meta"] == "↻ daily 09:00"
    assert item_view(Reminder("a", "x", now - timedelta(days=2)), now)["meta"] == "2d ago"
    assert item_view(Reminder("a", "x", now), now)["meta"] == ""
    v = item_view(Reminder("a", "x", now, due_at=datetime(2026, 12, 1, 8, 0)), now)
    assert v["overdue"] and not v["recurring"]


def test_list_shapes_and_done_groups(tmp_path):
    api = make(tmp_path)
    s = api._store
    for text, when in [("t", NOW - timedelta(hours=1)), ("w", datetime(2026, 11, 30, 9, 0)),
                       ("e", datetime(2026, 11, 20, 9, 0)), ("t2", NOW - timedelta(minutes=5))]:
        r = s.add(Parsed(text), NOW)
        s.complete(r.id, when)
    later = s.add(Parsed("later"), NOW)
    s.snooze(later.id, datetime(2026, 12, 2, 8, 0))
    d = api.list()
    assert [x["text"] for x in d["later"]] == ["later"] and d["later"][0]["meta"] == "until tomorrow 08:00"
    assert d["open"] == []
    assert [(x["text"], x["when"]) for x in d["done"]["today"]] == [("t2", "09:55"), ("t", "09:00")]
    assert [(x["text"], x["when"]) for x in d["done"]["week"]] == [("w", "Mon")]
    assert [(x["text"], x["when"]) for x in d["done"]["earlier"]] == [("e", "Nov 20")]
    assert d["look"] == {"theme": "dark", "accent": "#F26B3A", "size": "regular", "glass": "solid",
                         "opacity": 85, "position": "top-center", "animation": "slide"}


def test_mutations_and_snooze(tmp_path):
    api = make(tmp_path)
    s = api._store
    r = s.add(Parsed("a"), NOW)
    api.snooze(r.id, "tomorrow")
    assert s.get(r.id).snoozed_until == datetime(2026, 12, 2, 8, 0)
    api.snooze(r.id, "30m")
    assert s.get(r.id).snoozed_until == NOW + timedelta(minutes=30)
    api.complete(r.id)
    assert s.get(r.id).done_at == NOW
    api.uncomplete(r.id)
    assert s.get(r.id).done_at is None
    api.delete(r.id)
    assert s.get(r.id) is None
    assert api._scheduler.actions == 3 and "change" in api.calls and s.path.exists()


def test_set_setting(tmp_path):
    api = make(tmp_path)
    seen = []
    api.on_settings = seen.append
    assert api.set_setting("quiet_start", "22:30")["ok"]
    assert api._store.settings.quiet_start == time(22, 30)
    assert not api.set_setting("quiet_end", "25:00")["ok"]
    assert not api.set_setting("position", "middle")["ok"]
    assert not api.set_setting("accent", "red")["ok"]
    assert not api.set_setting("nope", 1)["ok"]
    r = api.set_setting("nag_min", 50.0)  # JS numbers arrive as floats
    assert r["ok"] and r["values"]["nag_min"] == 50 and r["values"]["nag_max"] == 60
    assert api.set_setting("nag_min", 70)["values"]["nag_max"] == 75  # range kept usable
    assert api.set_setting("theme", "light")["ok"] and api.list()["look"]["theme"] == "light"
    assert seen == ["quiet_start", "nag_min", "nag_min", "theme"]
    for v in ("top", "middle", "bottom"):
        for h in ("left", "center", "right"):
            assert api.set_setting("position", f"{v}-{h}")["ok"]
    assert api.set_setting("window_style", "frosted")["ok"] and not api.set_setting("opacity", 10)["ok"]
    assert api.set_setting("accent", "system")["ok"]
    assert api.set_setting("animation", "fade")["ok"] and not api.set_setting("animation", "spin")["ok"]
    look = api.look()
    assert look["glass"] == "frosted" and look["accent"].startswith("#") and len(look["accent"]) == 7
    assert "change" in api.calls and api._store.path.exists()


def test_get_settings_shape(tmp_path):
    g = make(tmp_path).get_settings()
    assert g["values"]["position"] == "top-center" and g["values"]["quiet_end"] == "08:00"
    assert [s["value"] for s in g["screens"]][:2] == ["primary", "mouse"]
    assert isinstance(g["sounds"], list) and g["look"]["accent"] == "#F26B3A"


def test_edit_round_trip_via_api(tmp_path):
    api = make(tmp_path)
    r = api._store.add(Parsed("Call the dentist", due_at=datetime(2026, 12, 1, 15, 0)), NOW)
    r.fired = True
    assert "dentist" in api.edit_text(r.id)
    assert api.save_edit(r.id, "Call the dentist at 16:00") == {"ok": True}
    r = api._store.get(r.id)
    assert r.due_at == datetime(2026, 12, 1, 16, 0) and not r.fired
    api.clear_time(r.id)
    assert api._store.get(r.id).due_at is None


def banner_api(tmp_path, n=2):
    api = make(tmp_path)
    items = [api._store.add(Parsed(f"i{k}", due_at=NOW), NOW) for k in range(n)]
    api._scheduler.current = Banner("timed", list(items))
    return api, items


def test_banner_done_rerenders_without_item(tmp_path):
    api, items = banner_api(tmp_path)
    api.banner_action("done", items[0].id)
    assert api._scheduler.current.items == [items[1]] and api.calls == ["change"]
    api.banner_action("done", items[1].id)
    assert api.calls[-1] == "close" and api._scheduler.closed == 1


def test_banner_snooze_dismiss_open(tmp_path):
    api, items = banner_api(tmp_path)
    api.banner_action("snooze_all_1h")
    assert all(api._store.get(i.id).snoozed_until == NOW + timedelta(hours=1) for i in items)
    assert api.calls[-1] == "close" and api._scheduler.closed == 1
    api.banner_action("snooze_10m")
    assert api._store.get(items[0].id).snoozed_until == NOW + timedelta(minutes=10)
    api.banner_action("dismiss")
    assert api.calls[-1] == "close"
    api.banner_action("open")
    assert api.calls[-1] == "open" and api._scheduler.closed == 4


def test_banner_resize_hook(tmp_path):
    api = make(tmp_path)
    got = []
    api.on_banner_resize = got.append
    api.banner_resize(120)
    assert got == [120]


def test_time_only_input_keeps_text(tmp_path):
    api = make(tmp_path)
    r = api._store.get(api.add_text("at 3")["id"])
    assert r.text == "At 3" and r.due_at == datetime(2026, 12, 1, 15, 0)
    api.save_edit(r.id, "at 4")
    assert api._store.get(r.id).text == "At 4" and api._store.get(r.id).due_at.hour == 16


def test_stop_after_auto_stop_still_transcribes(tmp_path):
    api = make(tmp_path, "buy milk")
    api._recorder.recording, api._recorder.kept = False, b"audio"
    res = api.stop_recording()
    assert res["ok"] and api._store.get(res["id"]).text == "Buy milk"


def test_bad_requests_do_not_raise(tmp_path):
    api = make(tmp_path)
    r = api._store.add(Parsed("a"), NOW)
    bad = {"ok": False, "error": "Bad request"}
    assert api.snooze(r.id, "2 weeks") == bad
    assert api.add_text(None) == bad and api.save_edit(r.id, 5) == bad
    assert api.banner_action("nope") == bad


def test_just_due_reads_now():
    assert item_view(Reminder("a", "x", NOW, due_at=NOW), NOW)["meta"] == "now"
    assert item_view(Reminder("a", "x", NOW, due_at=NOW - timedelta(seconds=59)), NOW)["meta"] == "now"


def test_closing_old_banner_keeps_newer_one(tmp_path):
    api, items = banner_api(tmp_path, n=1)
    newer = Banner("nag", [items[0]])
    api.on_change = lambda: setattr(api._scheduler, "current", newer)  # tick swapped banners meanwhile
    api.banner_action("done", items[0].id)
    assert api._scheduler.current is newer and api._scheduler.closed == 0 and "close" not in api.calls


def test_snooze_all_covers_items_beyond_banner(tmp_path):
    api, items = banner_api(tmp_path)
    extra = api._store.add(Parsed("extra"), NOW)
    api._scheduler.current.kind = "nag"
    api.banner_action("snooze_all_1h")
    assert all(api._store.get(r.id).snoozed_until == NOW + timedelta(hours=1) for r in items + [extra])


def test_deadline_star_streak_labels_and_links(tmp_path):
    from nudge.models import HistoryEntry
    api = make(tmp_path)
    s = api._store
    assert item_view(Reminder("a", "x", NOW, deadline=datetime(2026, 12, 4, 23, 59)), NOW)["meta"] == "due Fri"
    assert item_view(Reminder("a", "x", NOW, deadline=datetime(2026, 12, 1, 23, 59)), NOW)["meta"] == "due today"
    v = item_view(Reminder("a", "x", NOW, deadline=datetime(2026, 11, 30, 23, 59)), NOW)
    assert v["meta"].startswith("overdue") and v["overdue"]
    r = Reminder("w", "Water", NOW - timedelta(days=5), recurrence=Recurrence("daily"))
    hist = [HistoryEntry("w", "Water", NOW - timedelta(days=d)) for d in (1, 2, 3)]
    assert item_view(r, NOW, hist)["meta"] == "↻ daily · 🔥 3 days"
    star = s.add(Parsed("star"), NOW)
    other = s.add(Parsed("other"), NOW)
    api.set_important(star.id, True)
    assert api.list()["open"][0]["important"] is True
    api._scheduler.current = Banner("nag", [star, other])
    api.banner_action("snooze_all_1h")
    assert s.get(star.id).snoozed_until is None and s.get(other.id).snoozed_until is not None
    assert api.open_link("javascript:alert(1)") == {"ok": False, "error": "Bad request"}
    assert api.open_link("file:///C:/Windows") == {"ok": False, "error": "Bad request"}


def test_mic_blocked_is_reported_before_recording(tmp_path, monkeypatch):
    import nudge.api as api_mod
    api = make(tmp_path)
    monkeypatch.setattr(api_mod, "mic_blocked", lambda: True)
    r = api.start_recording()
    assert r["ok"] is False and r["fix"] == "mic" and not api._recorder.recording


def test_speech_status_and_about(tmp_path):
    api = make(tmp_path)
    assert api.speech_status()["status"] == "ready"  # transcribers without status count as ready
    a = api.about()
    assert a["version"] and a["data_dir"] == str(tmp_path)


def test_skip_update_and_welcome_flag(tmp_path):
    api = make(tmp_path)
    api._updater.status, api._updater.version = "available", "9.0.0"
    d = api.list()
    assert d["update"]["version"] == "9.0.0" and d["welcome"] is True
    api.skip_update()
    assert api.list()["update"] is None
    assert api.set_setting("welcome_done", True)["ok"] and api.list()["welcome"] is False
