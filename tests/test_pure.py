"""Fast tests for logic that needs no GPU, network or YouTube credentials."""
from clipper import review, transcribe
from clipper.__main__ import _secs
from clipper.download import parse_channel_line


def test_secs():
    assert _secs("75") == 75.0
    assert _secs("1:15") == 75.0
    assert _secs("1:02:03") == 3723.0


def test_parse_channel_line():
    assert parse_channel_line("https://x/@a | gta 6, GTA VI  # note") == ("https://x/@a", ["gta 6", "gta vi"])
    assert parse_channel_line("https://x/@a") == ("https://x/@a", [])
    assert parse_channel_line("# comment only") == ("", [])


def test_overlap():
    a, b = {"start": 0, "end": 10}, {"start": 5, "end": 30}
    assert review._overlap(a, b) == 0.5
    assert review._overlap(a, {"start": 20, "end": 30}) < 0


def _segs(words):
    return [{"words": [{"word": w} for w in words]}]


def test_caption_problem_flags_garbage():
    assert transcribe.caption_problem(_segs(["taco"] * 40 + ["another"] * 40)) is not None


def test_caption_problem_accepts_speech():
    text = ("rockstar confirmed the new map is bigger than anything they built before and the police now need "
            "witnesses before they respond which changes how every heist plays out in vice city this time around "
            "players can split up hide stolen cars in garages and even remove trackers before selling them later on")
    assert transcribe.caption_problem(_segs(text.split() * 2)) is None


def test_summarize_insights():
    from clipper import analytics
    rows = [{"title": f"t{i}", "channel": "A" if i % 2 else "B", "dur": 30 + i * 5, "kind": "short",
             "views": i * 100, "retention_pct": 50 + i} for i in range(10)]
    assert analytics.summarize(rows[:3]) is None  # too few samples
    text = analytics.summarize(rows)
    assert "Best source channels: A" in text
    assert "t9 (900)" in text.split("Titles that worked:")[1]
    assert "% watched" in text


def test_explainer_validate():
    from clipper import explainer
    sec = {"heading": "A heading", "text": "word " * 90, "broll": [["nope", 0, 10]]}
    bad = explainer.validate({"title": "A fine title", "sections": [sec] * 6})
    assert any("not prepared" in b for b in bad)
    assert not any("sections" in b or "words of narration" in b for b in bad)
    ok = explainer.validate({"title": "A fine title", "sections": [sec | {"text": "GTA 6 on PS5 " * 30}] * 6})
    assert not any("spell numbers" in b for b in ok)
    assert any("spell numbers" in b for b in explainer.validate(
        {"title": "A fine title", "sections": [sec | {"text": "it runs at 30 fps " * 20}] * 6}))
    assert any("sections; use" in b for b in explainer.validate({"title": "x", "sections": []}))


def test_add_to_playlist_creates_once(monkeypatch):
    from clipper import upload
    calls = []

    class Req:
        def __init__(self, out): self.out = out
        def execute(self): return self.out

    class Yt:
        def playlists(self): return self
        def playlistItems(self): return self
        def list(self, **k): return Req({"items": [{"id": "P1", "snippet": {"title": "GTA 6"}}]})
        def insert(self, **k):
            calls.append(k["body"])
            return Req({"id": "P2"})

    monkeypatch.setattr(upload, "granted", lambda s: True)
    monkeypatch.setattr(upload, "_service", lambda: Yt())
    assert upload.add_to_playlist("v1", "gta 6") == "P1"  # existing, case-insensitive
    assert upload.add_to_playlist("v2", "Cyberpunk 2077") == "P2"  # created private
    assert calls[1]["status"]["privacyStatus"] == "private"
    monkeypatch.setattr(upload, "granted", lambda s: False)
    assert upload.add_to_playlist("v3", "X") is None


def test_explainer_short_and_reactions(monkeypatch, tmp_path):
    from clipper import explainer
    (tmp_path / "shock.mp4").touch()
    monkeypatch.setattr(explainer, "FUFU", tmp_path)
    text = "EA killed this game. " + "word " * 60
    s = {"format": "short", "title": "A fine title", "hook": "EA KILLED IT",
         "sections": [{"text": text, "broll": [["nope", 0, 40]], "react": [["shock", "killed this"]]}]}
    assert [b for b in explainer.validate(s) if "not prepared" not in b] == []
    s["sections"][0] |= {"text": text + "Let's look at it.", "react": [["nomood", "not said"]]}
    bad = " ".join(explainer.validate(s))
    assert "filler phrase" in bad and "no mascot reaction" in bad and "not inside one sentence" in bad


def test_explainer_when():
    from clipper import explainer
    cues = [(0.0, 2.0, "Hello there."), (2.0, 4.0, "Now it explodes!")]
    assert explainer._when(cues, "Now") == 2.0
    assert 2.0 < explainer._when(cues, "EXPLODES") < 4.0
    assert explainer._when(cues, "missing") is None


def test_captions_subscribe_line(tmp_path):
    from clipper import captions
    clip = {"start": 0.0, "end": 20.0, "title": "A title"}
    captions.build([], clip, "Someone", tmp_path / "a.ass")
    assert "0:00:17.50,0:00:20.00,Cta" in (tmp_path / "a.ass").read_text(encoding="utf-8")
    captions.build([], clip | {"end": 10.0}, "Someone", tmp_path / "b.ass")
    assert ",Cta,," not in (tmp_path / "b.ass").read_text(encoding="utf-8")  # too short for it


def test_next_slot():
    import datetime as dt
    from clipper import upload
    slots, utc = ["12:00", "22:00"], dt.timezone.utc
    now = dt.datetime(2026, 12, 28, 7, 0, tzinfo=utc)  # 02:00 in New York
    a = upload.next_slot([], slots, now)
    b = upload.next_slot([a], slots, now)
    assert (a, b) == ("2026-12-28T17:00:00Z", "2026-12-29T03:00:00Z")
    assert upload.next_slot([a, b], slots, now) == "2026-12-29T17:00:00Z"
    assert upload.next_slot([], slots, dt.datetime(2026, 12, 28, 16, 50, tzinfo=utc)) == b  # under 20 min away
    assert upload.next_slot([], ["12:00"], dt.datetime(2026, 7, 1, 7, 0, tzinfo=utc)) == "2026-07-01T16:00:00Z"  # DST
