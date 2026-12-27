"""Narrated video in the channel's own voice, from a script Claude writes (no API key).

script.json: {"title", "thumb": {"top", "headline", "badge"}, "description", "tags", "playlist", "game",
              "sections": [{"heading", "text", "broll": [[video_id, start_sec, end_sec], ...],
                            "react": [[mood, "exact words he reacts to"], ...]}]}
"format": "short" = a vertical Short: one section, plus "hook" (the big words on screen at the start).
Each section = Kokoro voiceover + B-roll cut from the local copies (3 s shots with a slow zoom, text cards
skipped), karaoke captions, and Fufu the mascot popping up at the `react` words (assets/brand/fufu/<mood>.mp4).
The video opens on the hook; the title is stamped after the first sentence. NVDEC/NVENC do the heavy lifting.
"""
import json
import re
import subprocess
import wave
from itertools import zip_longest
from pathlib import Path

import cv2
import numpy as np

from . import captions, compile as comp, config, thumbnail, transcribe

OUT = config.WORKSPACE / "explainers"
W, H = comp.W, comp.H
IMPACT = r"C\:/Windows/Fonts/impact.ttf"  # shortcut: Windows font paths, ship fonts/ to run elsewhere
ARIAL = r"C\:/Windows/Fonts/arialbd.ttf"
YELLOW, RED = "0xFFE000", "0xE10600"
MUSIC_EXT = {".mp3", ".m4a", ".wav", ".ogg", ".flac"}
MUSIC_VOLUME = 0.09  # about -21 dB under the voice
SHOT = 3.0  # seconds per B-roll cut; quick cuts keep commentary videos moving
VOICE = "am_puck"  # widest pitch range of Kokoro's male voices (am_michael sounded flat); keep it for consistency
SPEED = 1.12
SHORT_W, SHORT_H = 1080, 1920
FILLER = re.compile(r"in this video|let'?s (take a )?look at|quick recap|without further ado|let'?s dive|"
                    r"tell me in the comments|see you in the next", re.I)


def _channel_name():
    cache = config.WORKSPACE / "channel.json"
    if not cache.exists():
        from . import upload
        snip = upload._service().channels().list(part="snippet", mine=True).execute()["items"][0]["snippet"]
        cache.write_text(json.dumps({"title": snip["title"]}), encoding="utf-8")
    return json.loads(cache.read_text(encoding="utf-8"))["title"]


BRAND = config.ROOT / "assets" / "brand"
# (source file, start s, length s): Fufu Gamer art from ChatGPT, animated by ffmpeg (name is part of the art)
BRAND_CUTS = {"outro": ("outro_fufu.mp4", 0, 6)}  # no intro: a logo before the hook loses viewers
FUFU = BRAND / "fufu"  # mascot reactions on green screen, one file per mood (PLAYBOOK 6a)


def _brand(kind):
    """Outro from assets/brand/, normalised once to the section format; None if absent."""
    src, a, d = BRAND_CUTS[kind]
    if not (BRAND / src).exists():
        return None, 0.0
    out = BRAND / f"{kind}.ready.mp4"
    if not out.exists() or out.stat().st_mtime < (BRAND / src).stat().st_mtime:
        vf = f"scale={W}:{H}:flags=lanczos,fps=30,format=yuv420p,fade=t=out:st={d - 0.5}:d=0.5"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(a), "-t", str(d), "-i", str(BRAND / src),
                        "-vf", vf, "-af", f"loudnorm=I=-16:TP=-1.5,aresample=48000,afade=t=out:st={d - 0.5}:d=0.5",
                        "-ac", "2", "-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr", "-cq", "19", "-b:v", "0",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(out)], check=True)
    return out, d


_KOKORO = []


def _sentences(text):
    return re.split(r"(?<=[.!?])\s+", text.strip())


def _sfx(kind, sr):
    """Tiny synthesised sound effects, so there is nothing to license."""
    if kind == "pop":
        t = np.arange(int(sr * 0.13)) / sr
        return 0.30 * np.sin(2 * np.pi * (350 * t + 2600 * t ** 2)) * np.exp(-t * 28)
    t = np.linspace(0, 1, int(sr * 0.35))
    noise = np.convolve(np.random.default_rng(1).normal(size=len(t)), np.ones(12) / 12, "same")
    return 0.35 * noise * np.sin(np.pi * t) ** 2


def _when(cues, phrase):
    """Second at which `phrase` is spoken (by share of characters), or None."""
    for t0, t1, sentence in cues:
        i = sentence.lower().find(phrase.lower())
        if i >= 0:
            return t0 + (t1 - t0) * i / len(sentence)
    return None


def _tts(text, out, react=()):
    """Voice-over with sound effects. Returns (seconds, sentence cues, [(second, mood)])."""
    transcribe._add_cuda_dlls()
    from kokoro_onnx import Kokoro
    if not _KOKORO:  # load the 325 MB model once per run, not once per section
        _KOKORO.append(Kokoro(str(config.ROOT / "models/tts/kokoro-v1.0.onnx"),
                              str(config.ROOT / "models/tts/voices-v1.0.bin")))
    k = _KOKORO[0]
    # one sentence per call: long passages overflow Kokoro's context and come out garbled
    chunks, sr, cues, t = [], 24000, [], 0.0
    for sentence in _sentences(text):
        samples, sr = k.create(sentence, voice=VOICE, speed=SPEED, lang="en-us")
        cues.append((t, t + len(samples) / sr, sentence))
        gap = 0.35 if sentence.endswith(("?", "...")) else 0.12  # let a question or a tease hang, else keep moving
        t += len(samples) / sr + gap
        chunks += [samples, np.zeros(int(sr * gap))]
    pcm = np.concatenate(chunks + [np.zeros(int(sr * 0.35))])  # breath between sections
    rate = len(text.split()) / (len(pcm) / sr)
    # shortcut: speaking-rate check only (normal is 2.4-3.4 words/s); a Whisper read-back would catch more
    if not 1.8 <= rate <= 4.2:
        raise RuntimeError(f"voice-over looks garbled ({rate:.1f} words/s) for: {text[:60]}...")
    moods = [(_when(cues, phrase), mood) for mood, phrase in react]
    for at, kind in [(0.0, "whoosh")] + [(at, "pop") for at, _ in moods]:
        fx, i = _sfx(kind, sr), int(at * sr)
        pcm[i:i + len(fx)] += fx[:len(pcm) - i]
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes())
    return len(pcm) / sr, cues, moods


def _ass_time(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def _captions(cues, out, vertical=False):
    """Burned-in karaoke captions: a few words at a time, the spoken word in yellow, timed by share of characters."""
    w, h, size, per, margin = (SHORT_W, SHORT_H, 96, 3, 860) if vertical else (W, H, 84, 4, 110)
    head = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {w}\nPlayResY: {h}\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
            "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
            f"Style: Cap,Arial,{size},&H0000E0FF,&H00FFFFFF,&H00000000,&H96000000,-1,1,7,3,2,60,60,{margin}\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Text\n")
    lines = []
    for t0, t1, sentence in cues:
        words = sentence.upper().split()
        rate, t = (t1 - t0) / (sum(len(x) for x in words) or 1), t0
        for i in range(0, len(words), per):
            part = words[i:i + per]
            d = rate * sum(len(x) for x in part)
            text = " ".join(f"{{\\k{round(100 * rate * len(x))}}}{x}" for x in part)
            lines.append(f"Dialogue: 0,{_ass_time(t)},{_ass_time(t + d)},Cap,{text}")
            t += d
    Path(out).write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def library():
    """Official trailer footage prepared by `clipper library` (currently Rockstar GTA VI): clean 4K footage, safe default B-roll."""
    f = config.WORKSPACE / "library.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def _normal(src, start, end, w, h):
    """The range as w x h, 30 fps H.264 without sound; cached. One format for every shot: ffmpeg's concat breaks on
    mixed codecs, and a change of size in the middle would restart the overlays."""
    out = src.parent / f"norm_{src.stem}_{int(start)}_{int(end)}_{w}x{h}.mp4"
    if not out.exists():
        fit = (f"force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}" if h > w else
               f"force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2")
        tmp = out.with_suffix(".part.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-threads", str(config.CPU_THREADS), "-hwaccel", "cuda",
                        "-ss", str(start), "-to", str(end), "-i", str(src), "-an", "-vf", f"scale={w}:{h}:{fit},fps=30",
                        "-filter_threads", str(config.CPU_THREADS), "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr",
                        "-cq", "16", "-b:v", "0", "-g", "30", "-pix_fmt", "yuv420p", str(tmp)], check=True)
        tmp.replace(out)
    return out


def _shots(broll, need, w=W, h=H):
    """SHOT-second windows from hi-res copies of the given ranges, skipping text cards/faces, cycled to `need` s."""
    from . import download
    groups, low = [], False
    official = {v["id"] for v in library()}  # game characters' faces are fine; only creators' webcams are not
    for vid, start, end in broll:
        if vid in official:  # trailers open with a rating card and end on logo cards
            dur = next(v["duration"] for v in library() if v["id"] == vid)
            start, end = max(start, 7), min(end, dur - 9)
        try:
            src, t, stop = download.fetch_range(vid, start, end), 0.0, None
        except Exception as e:  # network/bot check: the low-bitrate local copy still makes a video
            print(f"  hi-res B-roll failed for {vid} ({str(e)[:60]}); using the local copy")
            src, t, stop = config.WORKSPACE / vid / "source.mp4", float(start), float(end)
        cap = cv2.VideoCapture(str(src))
        if stop is None:
            stop = cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 30)
        good = []
        groups.append(good)
        low = low or cap.get(cv2.CAP_PROP_FRAME_HEIGHT) < 1440
        clip, t0 = _normal(src, t, stop, w, h), t
        while t + SHOT <= stop:
            cap.set(cv2.CAP_PROP_POS_MSEC, 1000 * (t + SHOT / 2))
            ok, img = cap.read()
            if ok and thumbnail._score(cv2.resize(img, (thumbnail.W, thumbnail.H)), faces=vid not in official) > 0:
                good.append((clip, t - t0))
            t += SHOT
        cap.release()
    good = [x for row in zip_longest(*groups) for x in row if x]  # alternate between the ranges
    if not good:
        raise RuntimeError(f"no usable B-roll in {broll}")
    shots, i = [], 0
    while len(shots) * SHOT < need + SHOT:
        shots.append(good[i % len(good)])
        i += 1
    return shots, low


def _shots_or_library(n, sec, need, w, h):
    """Section B-roll; if none of it is usable, a slice of official Rockstar footage instead."""
    try:
        return _shots(sec["broll"], need, w, h) + (sec["broll"],)
    except RuntimeError:
        lib = [v for v in library() if v["duration"] >= 150]
        if not lib:
            raise
        v = max(lib, key=lambda v: v["duration"])
        start = (n * 137) % int(v["duration"] - 130)
        print(f"  section {n}: no usable B-roll, using official footage {v['id']} {start}-{start + 120}s")
        broll = [[v["id"], start, start + 120]]
        return _shots(broll, need, w, h) + (broll,)


def _esc(path):
    return str(path).replace("\\", "/").replace(":", r"\:")


def _green(clip):
    """Background colour of a mascot clip (each AI generation has a slightly different green)."""
    cap = cv2.VideoCapture(str(clip))
    ok, img = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError(f"cannot read {clip}")
    b, g, r = (int(v) for v in np.median(img[5:45, 5:45], axis=(0, 1)))
    return f"0x{r:02X}{g:02X}{b:02X}"


def key(clip, height):
    """ffmpeg filters that cut Fufu out of his green screen at the given height."""
    return f"chromakey={_green(clip)}:0.13:0.05,scale=-2:{height}"


def _section(n, sec, total, work, brand, s):
    """One rendered section. s: the script (title card on section 1, subscribe card on the last, short = vertical)."""
    short = s.get("format") == "short"
    w, h = (SHORT_W, SHORT_H) if short else (W, H)
    wav = work / f"{n:02d}.wav"
    dur, cues, moods = _tts(sec["text"], wav, sec.get("react", []))
    _captions(cues, work / f"{n:02d}.ass", short)
    shots, low, broll = _shots_or_library(n, sec, dur, w, h)
    lst = work / f"{n:02d}.txt"
    lst.write_text("".join(f"file '{Path(p).as_posix()}'\ninpoint {t:.2f}\noutpoint {t + SHOT:.2f}\n" for p, t in shots),
                   encoding="utf-8")
    texts = {"head": sec.get("heading", "").upper(), "brand": brand.upper(), "hook": s.get("hook", "").upper(),
             "title": s["title"].upper(), "game": s.get("game", "").upper() or brand.upper(),
             "sub": captions.CTA.replace("\\N", "\n") if short else "SUBSCRIBE FOR DAILY GAMING NEWS",
             "credit": "Footage: " + ", ".join(sorted({json.loads((config.WORKSPACE / v / "meta.json").read_text(
                 encoding="utf-8"))["channel"] for v, _, _ in broll}))}
    for k, v in texts.items():
        (work / f"{n:02d}.{k}.txt").write_text(v, encoding="utf-8", newline="\n")  # drawtext draws \r as a line
    tf = lambda k: f"textfile='{_esc(work / f'{n:02d}.{k}.txt')}'"  # noqa: E731
    if short:
        f = [f"drawtext={tf('hook')}:fontfile='{IMPACT}':fontsize=108:fontcolor={YELLOW}:x=(w-tw)/2:y=330"
             f":box=1:boxcolor=black@0.8:boxborderw=26:enable='lt(t,3.5)'",
             f"drawtext={tf('credit')}:fontfile='{ARIAL}':fontsize=30:fontcolor=white@0.85:x=(w-tw)/2:y=150"
             f":box=1:boxcolor=black@0.5:boxborderw=10",
             f"drawtext={tf('sub')}:fontfile='{IMPACT}':fontsize=84:fontcolor=white:x=(w-tw)/2:y=330:text_align=C"
             f":box=1:boxcolor={RED}:boxborderw=22:enable='gt(t,{dur - captions.CTA_SEC})'"]
    else:
        stamp = cues[0][1]  # the title lands after the opening line, not before it
        h0 = stamp + 2.0 if n == 1 else 0.2
        slide = f"if(lt(t-{h0},0.35),-tw+(tw+110)*(t-{h0})/0.35,110)"
        f = [f"drawbox=x=0:y=ih-470:w=26:h=130:color={RED}:t=fill:enable='between(t,{h0},{h0 + 4})'",
             f"drawtext={tf('head')}:fontfile='{IMPACT}':fontsize=96:fontcolor={YELLOW}:x='{slide}':y=h-462"
             f":box=1:boxcolor=black@0.72:boxborderw=22:enable='between(t,{h0},{h0 + 4})'",
             f"drawtext={tf('brand')}:fontfile='{IMPACT}':fontsize=48:fontcolor=white:x=w-tw-60:y=50"
             f":box=1:boxcolor={RED}@0.9:boxborderw=14",
             f"drawtext={tf('credit')}:fontfile='{ARIAL}':fontsize=30:fontcolor=white@0.85:x=50:y=50"
             f":box=1:boxcolor=black@0.5:boxborderw=10"]
        if n == 1:
            a, on = f"min(1,(t-{stamp})/0.15)", f"enable='between(t,{stamp},{stamp + 1.9})'"
            f += [f"drawtext={tf('game')}:fontfile='{IMPACT}':fontsize=210:fontcolor=white:alpha='{a}'"
                  f":borderw=10:bordercolor=black:x=(w-tw)/2:y='h/2-330+60*(1-{a})':{on}",
                  f"drawtext={tf('title')}:fontfile='{IMPACT}':fontsize=120:fontcolor={YELLOW}:alpha='{a}'"
                  f":borderw=8:bordercolor=black:x=(w-tw)/2:y='h/2-60+60*(1-{a})':{on}"]
        if n == total:
            s0 = max(0.0, dur - 3)
            f += [f"drawbox=x=(iw-1500)/2:y=ih/2-110:w=1500:h=220:color={RED}:t=fill:enable='gt(t,{s0})'",
                  f"drawtext={tf('sub')}:fontfile='{IMPACT}':fontsize=110:fontcolor=white"
                  f":x=(w-tw)/2:y=(h-th)/2:enable='gt(t,{s0})'"]
    # slow zoom in on one shot, out on the next: a triangle wave, so the size never jumps inside a shot
    z = f"(1+0.10*abs(mod(t,{2 * SHOT})-{SHOT})/{SHOT})"
    base = (f"fps=30,libplacebo=w={w}:h={h}:crop_w='ih*{w}/{h}/{z}':crop_h='ih/{z}':format=yuv420p"
            + (",cas=0.35" if low else ""))  # light sharpening for footage upscaled from below 1440p
    graph, last, inputs = [f"[0:v]{base}[v0]"], "v0", []
    mh = 800 if short else 640
    for i, (at, mood) in enumerate(moods, 1):  # mascot pops up from the bottom edge
        inputs += ["-itsoffset", f"{at:.2f}", "-i", str(FUFU / f"{mood}.mp4")]
        graph.append(f"[{i + 1}:v]{key(FUFU / f'{mood}.mp4', mh)}{',hflip' if short else ''}[m{i}]")
        graph.append(f"[{last}][m{i}]overlay=x={'0' if short else 'W-w-20'}"
                     f":y='H-h+h*max(0,1-(t-{at:.2f})/0.15)':eof_action=pass[v{i}]")
        last = f"v{i}"
    graph.append(f"[{last}]" + ",".join(f) + f",ass='{_esc(work / f'{n:02d}.ass')}',format=yuv420p[out]")
    out = work / f"{n:02d}.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-init_hw_device", "vulkan",
                    "-hwaccel", "cuda", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(wav), *inputs,
                    "-filter_complex", ";".join(graph), "-map", "[out]", "-map", "1:a:0", "-t", f"{dur:.2f}",
                    "-c:v", "h264_nvenc", "-preset", "p6", "-tune", "hq", "-rc", "vbr", "-cq", "19", "-b:v", "0",
                    "-maxrate", "40M", "-bufsize", "80M", "-pix_fmt", "yuv420p",
                    "-af", "loudnorm=I=-14:TP=-1.5,aresample=48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k",
                    "-threads", str(config.CPU_THREADS), "-filter_complex_threads", str(config.CPU_THREADS),
                    str(out)], check=True)
    return out, dur


def validate(s):
    """Problems in a script, as plain sentences the script writer can act on (empty list = good)."""
    bad = []
    secs = s.get("sections") or []
    short = s.get("format") == "short"
    lo, hi, wlo, whi = (1, 1, 50, 110) if short else (5, 9, 450, 900)
    if not lo <= len(secs) <= hi:
        bad.append(f"{len(secs)} sections; use {lo}-{hi}")
    words = sum(len(sec.get("text", "").split()) for sec in secs)
    if not wlo <= words <= whi:
        bad.append(f"{words} words of narration; use {wlo}-{whi}")
    if short and not 3 <= len(s.get("hook", "")) <= 20:
        bad.append("a short needs a hook of 3-20 characters (longer runs off the screen)")
    if secs and len(_sentences(secs[0].get("text", ""))[0].split()) > 14:
        bad.append("the opening sentence is over 14 words; open with one short punch")
    if not 5 <= len(s.get("title", "")) <= 60:
        bad.append("title must be 5-60 characters")
    for n, sec in enumerate(secs, 1):
        if not short and not 3 <= len(sec.get("heading", "")) <= 40:
            bad.append(f"section {n}: heading must be 3-40 characters")
        if len(sec.get("text", "").split()) < 25:
            bad.append(f"section {n}: narration under 25 words")
        if re.search(r"\d{2}", sec.get("text", "")):  # "GTA 6" and "PS5" are fine; "30" and "212" are not
            bad.append(f"section {n}: spell numbers of two or more digits as words (the voice reads them badly)")
        if m := FILLER.search(sec.get("text", "")):
            bad.append(f"section {n}: filler phrase '{m.group()}'; say the point instead")
        for mood, phrase in sec.get("react", []):
            if not (FUFU / f"{mood}.mp4").exists():
                bad.append(f"section {n}: no mascot reaction '{mood}' in {FUFU}")
            if not any(phrase.lower() in x.lower() for x in _sentences(sec.get("text", ""))):
                bad.append(f"section {n}: react words '{phrase}' are not inside one sentence of the text")
        if not sec.get("broll"):
            bad.append(f"section {n}: no broll")
        for item in sec.get("broll", []):
            if len(item) != 3:
                bad.append(f"section {n}: broll entries are [video_id, start_sec, end_sec]")
                continue
            vid, a, b = item
            if not (config.WORKSPACE / str(vid) / "source.mp4").exists():
                bad.append(f"section {n}: video {vid} is not prepared (run: python -m clipper prepare <url>)")
            elif b - a < 30:
                bad.append(f"section {n}: broll range {a}-{b} is under 30 seconds")
    return bad


def build(script_path):
    script_path = Path(script_path)
    s = json.loads(script_path.read_text(encoding="utf-8"))
    bad = validate(s)
    if bad:
        raise SystemExit("script problems:\n  - " + "\n  - ".join(bad))
    work = OUT / script_path.stem
    work.mkdir(parents=True, exist_ok=True)
    brand = _channel_name()
    short = s.get("format") == "short"
    parts, chapters, t = [], [], 0.0
    for n, sec in enumerate(s["sections"], 1):
        print(f"  [{n}/{len(s['sections'])}] {sec.get('heading', s['title'])}")
        out, dur = _section(n, sec, len(s["sections"]), work, brand, s)
        parts.append(out)
        chapters.append(f"{comp._ts(t)} {sec.get('heading', '')}")
        t += dur
    outro, d_out = _brand("outro") if not short else (None, 0.0)
    if outro:
        parts.append(outro)
        t += d_out
    (work / "list.txt").write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in parts), encoding="utf-8")
    final = work / "final.mp4"
    tracks = sorted(p for p in (config.ROOT / "assets" / "music").glob("*") if p.suffix.lower() in MUSIC_EXT)
    if tracks:  # quiet bed under the voice; video stream is copied, only audio is re-encoded
        track = tracks[sum(map(ord, script_path.stem)) % len(tracks)]
        print(f"  music: {track.name}")
        mix = (f"[1:a]volume={MUSIC_VOLUME},afade=t=in:d=2,afade=t=out:st={max(0, t - 4):.2f}:d=4[m];"
               f"[0:a][m]amix=inputs=2:duration=first:normalize=0[a]")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "list.txt",
                        "-stream_loop", "-1", "-i", str(track), "-filter_complex", mix, "-map", "0:v:0",
                        "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{t:.2f}",
                        "-movflags", "+faststart", str(final.resolve())], check=True, cwd=work)
    else:
        print("  no music: put royalty-free tracks in assets/music/ (see assets/music/README.md)")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy",
                        "-movflags", "+faststart", str(final.resolve())], check=True, cwd=work)
    from . import review
    got = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(final)], capture_output=True, text=True).stdout or 0)
    if abs(got - t) > 3:
        raise RuntimeError(f"final video is {got:.0f}s but the narration is {t:.0f}s")
    review.sheet(final, work / "final.sheet.jpg")
    vids = sorted({v for sec in s["sections"] for v, _, _ in sec["broll"]} | set(s.get("sources", [])))
    metas = [json.loads((config.WORKSPACE / v / "meta.json").read_text(encoding="utf-8")) for v in vids]
    spans = [(config.WORKSPACE / v / "source.mp4", a, b) for sec in s["sections"] for v, a, b in sec["broll"]][:8]
    thumbs = [] if short else thumbnail.make(spans, work / "thumb.jpg", **s.get("thumb", {}))
    info = {"file": str(final), "thumbs": thumbs, "thumb": thumbs[0] if thumbs else "", "status": "review",
            "title": s["title"], "tags": s.get("tags", []), "playlist": s.get("playlist", ""),
            "format": "short" if short else "long", "dur": round(t, 1),
            "description": s.get("description", "") + ("" if short else "\n\nChapters:\n" + "\n".join(chapters))
            + "\n\nFootage and reporting credit:\n" + "\n".join(f"{m['channel']}: {m['url']}" for m in metas)
            + "\n\nVoice and mascot are made with AI tools; the script and opinions are ours."}
    (work / "info.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    return work, info, t


def upload_it(script_path, pick=1):
    from . import upload
    work = OUT / Path(script_path).stem
    info = json.loads((work / "info.json").read_text(encoding="utf-8"))
    short = info.get("format") == "short"
    script = json.loads(Path(script_path).read_text(encoding="utf-8"))
    meta = json.loads((config.WORKSPACE / script["sections"][0]["broll"][0][0] / "meta.json").read_text(encoding="utf-8"))
    info["youtube_id"] = upload.upload(info["file"], meta, info, shorts=short)
    info["status"], info["thumb_set"] = "uploaded", False
    if not short:  # YouTube has no thumbnail API for Shorts
        info["thumb"] = info["thumbs"][min(pick, len(info["thumbs"])) - 1]
        info["thumb_set"] = upload.set_thumbnail(info["youtube_id"], info["thumb"])
    (work / "info.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    return info
