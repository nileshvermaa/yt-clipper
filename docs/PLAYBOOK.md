# Editing playbook

Everything an operator (a person or any AI model) needs to produce the same quality every day. The code enforces
what it can; this file holds the judgment calls. The scheduled tasks in `docs/tasks/` reference it.

## 0. Channel identity (pivot, Dec 2026)

- The channel is now **Fufu Gamer** (handle **@FufuGamerYT**; it was ClipGTAGamer / GTA 6 only). Why: GTA 6 hype is
  fading after launch and a small channel needs a wider audience. Scope: news and updates across all games: big
  releases, patches, reveals and leaks, showcases (Game Awards, Nintendo Directs, State of Play), hidden details and
  tips for whatever game is trending this week. GTA 6 stays one game among many.
- Rename and handle change are done by a human in YouTube Studio (Customization > Basic info); the code reads the
  channel name from the API, so overlays follow automatically.
- **Playlists:** every Short and video carries `"playlist"`: the game's name ("GTA 6", "Cyberpunk 2077",
  "Nintendo Switch 2") or a format ("Weekly Gaming News"). Upload adds it to that playlist, creating it Private.
  This needs the full `youtube` scope: run `python -m clipper auth` once; without it uploads still work and the
  playlist step is skipped. Use the game's common short name so playlists do not split ("GTA 6", not "GTA VI").
- Mix per day: at least 2 different games across the 5 Shorts; the narrated video is the week's biggest story.
- After renaming the channel, delete `workspace/channel.json` (cached channel name for the top-right tag), or
  videos keep the old name.
- Esports events (e.g. PGL Major, Dec 2026): best Shorts are clutch/highlight compilations with caster audio
  (one play = one clip; the on-screen label names the player). Reject sources uploaded as vertical 9:16 (their
  own banner and captions collide with ours) and music-only highlight videos for Shorts (no transcript); the
  latter are still good long-form B-roll. Check the player's team before writing a description.
- `explain` falls back to Rockstar's GTA trailers when a section has no usable footage: for other games make sure
  every range is clean gameplay (grid check), or the fallback puts GTA footage in the video.
- A manual run on a day the 11:00 run is still working: stop that session AND kill its background retry loop
  (bash + `clipper explain` processes), or it keeps restarting and holding the lock.

## 1. Daily output and load

- One scheduled run a day at 11:00 (`docs/tasks/daily-run.md`): trend search -> 3 clipped Shorts + 2 own-voice Shorts + 1 narrated video ->
  review -> upload. YouTube quota allows 6 uploads/day; the quota day follows Pacific time, so `status` can show
  yesterday's date in the morning in India. The weekly compilation is manual now (`docs/tasks/weekly-compilation.md`).
- Only one clipper command runs at a time (file lock). Do not start manual runs while the 11:00 run is working:
  a blocked `explain` simply exits and that day's video is lost.
- `PREPARE_MAX_VIDEOS=2` new downloads per run, `CPU_THREADS=3`, decode/scale/encode on the GPU. One run at a time
  (file lock). `MAX_UPLOADS_PER_RUN` is 4 in `.env`; the daily run sets it to 3 for one command, own-voice Shorts go through `explain --upload`. Never raise the others to "catch up"; the backlog of approved clips is the buffer.
- Everything uploads **Private with a publish time**: each upload takes the next free slot of `PUBLISH_SLOTS` in `.env`
  (12:00 to 22:00 US Eastern, every 2 h = 22:30 to 08:30 in India in winter) and YouTube makes it public then. Why: 29% of
  views are from the US, and dumps of many Shorts did badly. **Nobody looks at a video between your review and the
  public**, so approve only what you would defend: right game, true claims, no gossip about real people, readable text,
  credit shown. If unsure, reject. To stop one: Studio > Content > its visibility > Private. To switch it all off: empty
  `PUBLISH_SLOTS`. A "did not accept the publish time" warning means the video stays Private: report it. `upload-pending` takes the newest downloads first,
  so fresh news goes out before the older backlog.

## 2. Picture quality (why things looked like 360p, and the rules that fixed it)

| Rule | Reason | Enforced by |
|---|---|---|
| Never render from `workspace/<id>/source.mp4` | it is a 1.3-2.9 Mbps analysis copy | `download.fetch_range` / `stream_inputs` fetch the best 8-bit stream (up to 4K) for just the needed seconds |
| No 9:16 crop from sources under 1440p | a 608 px crop upscaled to 1080 is soft | `MIN_CROP_HEIGHT`; such clips use the full-frame layout |
| Resolution first, codec second | until 26 Dec 2026 the downloader preferred VP9 at any size, so videos that offer VP9 only at 360p gave 360p footage although 1080p H.264 existed | `fetch_range` format string; `stream_inputs` ignores anything under 1080p |
| Long-form renders at 2560x1440 | YouTube gives 1440p uploads its better encoder | `compile.W, H` |
| Judge quality after YouTube finishes HD processing | fresh uploads play at 360p for up to an hour | wait before judging |

## 3. Shorts: picking clips

- Open with a hook in the first sentence; understandable alone; end on a finished thought; 25-75 s, shorter is
  better (under 35 s clips are replayed; long ones lose ~80% of viewers on this channel).
- Opening line (rules borrowed from SupoClip's opening review): never start on a dangling conjunction ("But",
  "And", "Because", "So that's why"), on a 1-2 word fragment ("No. No? Ah!"), or on banter before the point. Move
  the start to the first self-contained sentence; if that loses more than ~15 s or the point, pick another moment.
- In list videos ("50 details", "20 secrets"), one item = one clip: start where the item is named, end when the
  narrator moves to the next one.
- Skip ads, sponsor reads, "subscribe" asks, and rumors naming real people.
- Reject clips whose footage is another game than the one the narration is about (e.g. GTA 5 / Red Dead footage
  in "everything you need to know" GTA 6 videos).
- Title: 3-7 words, under 45 characters, the game's name early, one word in CAPS, ends with "..." or "!?". True to
  the clip. Concrete news hooks win ("Kodak Black is IN GTA 6"); "Concept"/"Fan Concept" titles flop.
- If `candidates.txt` ends with "WHAT WORKS ON THIS CHANNEL", follow it: it is this channel's own analytics.

- Automatic on every Short of 15 s or more: in the last 2.5 s Fufu points at "SUBSCRIBE FOR DAILY GAMING SECRETS". Why: by
  27 Dec 2026 the channel had 218,512 views and 41 subscribers. Check subscribers gained in Studio after two weeks.
- **Search terms:** `stats` lists what viewers typed into YouTube search to find us (about 10% of views, and they watch
  more: 78% against 72% from the Shorts feed). Give at least 1 Short a day to one of those topics from a new angle
  (never the same clip), with the searched words first in the title: "GTA 6 marked bills: ...".

## 3a. Finding trending sources

- `trends` alone is not enough after launch: also search YouTube for this week's most-viewed videos (filter
  `sp=CAMSBAgCEAE`) with the phrases players type: "hidden details", "secrets", "things you can do", "tips and
  tricks", "easter eggs", "first mission". Topics that worked: launch reviews (IGN, gameranx), "50 details" lists
  (T5G), missables and money tips (BiggySweats), easter eggs (ZacCoxTV), car/weapon mechanics (HarmNone).
- Best Shorts sources are narrated list/tips videos (one item = one clip, 25-45 s). Poor sources: livestreams and
  multi-hour walkthroughs (no hooks, huge downloads), funny-moment compilations (profanity, source captions),
  facecam-heavy "testing" videos, "everything you need to know" videos that cut to GTA 5 / Red Dead footage,
  "mods/cheats" results (mostly older-game mods or clickbait), and regional esports drama (BGMI/Free Fire gossip:
  big views, wrong audience, non-English).
- Never re-upload someone's full video or full mission playthrough (copyright strikes, reused-content
  demonetisation). Make a narrated breakdown with short credited excerpts instead.
- Story topics (first mission, endings) are allowed with "(SPOILERS)" in the title and thumbnail badge.

## 4. Shorts: review (contact sheet) - reject when unsure

Approve only if: picture sharp; subject in frame; on-screen text readable and not clipped at the edges; our captions
do not sit on the source's own big captions or on stream chat; no black/loading frames; not a near-duplicate.
Known bad sources for cropping: channels with huge burned-in captions (Hazard), live streams with chat overlays.
- Source's big title text cut off at the edges, but the clip is good: re-render it full-frame instead of rejecting
  (status back to `selected`, delete `clipN/short*`, run `FRAMING=blur python -m clipper finish`).
- Reject: a webcam face filling the frame in most of the sheet, footage of another game, a clip that runs into the
  narrator's next item, a source caption sitting on top of ours, grey/broken frames.
- The `reaction` layout (gameplay on top, facecam below) is acceptable when the gameplay half shows the topic.

## 5. Narrated video: script

- Topic: from `python -m clipper trends`: this week's most-viewed uploads, what people are searching on YouTube
  right now, and Rockstar's newest official uploads. A new official upload is always the top topic. Real news about one game only; one topic per video;
  never a topic already in `workspace/explainers/*.json`.
- **Commentary, not narration.** A list of facts read aloud is what made the channel feel stale. Every script has one
  open question or claim, asked in section 1 and answered in the last ("Did EA throw away the best idea in years?
  ... I say yes, because"). Each section must change the answer; if it only adds a fact, cut it.
- 6-8 sections, 450-650 words. Audience: gamers aged 16-30. Sentence one is a punch of at most 14 words that a
  stranger understands ("EA killed this game."), sentence two makes it worse. Never open with context or a greeting.
- Take a side: at least three sections carry an opinion, joke, comparison or warning in the first person. Vary the
  rhythm: a long sentence, then two words. Close sections on a tease or a sting, not on a summary.
- End with a one-word vote ("sell or rest"), then one subscribe line with a reason. `explain` refuses filler
  ("let's look at", "quick recap", "in this video", "tell me in the comments").
- The visuals must not lie: if the leaked clip itself is not on screen, say "the clips show", never "this is".
- `"react": [["shock", "exact words"], ...]` per section: Fufu pops up (with a pop sound) when those words are
  spoken. 1-2 per section, on the emotional word, never two within 2 s. Moods = files in `assets/brand/fufu/`.
- Original commentary in your own words. Attribute ("Rockstar confirmed", "according to previews"); mark rumors
  as rumors; say only what the source transcripts support; no profanity.
- Spell numbers as words ("thirty frames per second"); "GTA 6" and "PS5" stay as they are. `explain` refuses
  scripts with multi-digit numbers, wrong length, or unprepared videos and says why.

## 5a. Own-voice Shorts (`"format": "short"`)

Our script and voice over gameplay instead of another channel's audio. Why: Shorts are where the views are (Dec 2026:
long videos had 0-14 views each, Shorts averaged about 1,000), and YouTube can demonetise a whole channel for reused clips.
- Same JSON as a narrated video, plus `"format": "short"` and `"hook"` (3-20 characters, on screen for the first 3.5 s);
  exactly one section, 50-110 words (about 17-35 s). `explain` builds it, `explain --upload` uploads it as a Short.
- Order: punch, twist, the payoff, one honest caveat, a question. 3-4 reactions.
- B-roll: two ranges, footage at 1440p or better (centre crop). Check the first second: it is the thumbnail and the
  scroll-stopper, so an explosion, a face or a vehicle; no half bodies, logos, menus or black.
- `stats` prints "Our own narrated Shorts" against clipped Shorts. After about 15 of them compare the medians and
  move the daily mix toward the winner.

## 6. Narrated video: footage and look

- `broll` ranges: 60-150 s where that topic is discussed **and game footage is on screen**. If a source shows
  another game or mostly a webcam, take footage from another prepared video of the same game and keep the original in `sources`.
- **Prefer official footage.** `workspace/library.json` lists Rockstar's own trailers (prepared by
  `python -m clipper library`, 4K, no creator overlays). Use their ids in `broll` whenever the section is general
  (intro, story, characters, outro). Use creators' footage only when the section needs that specific material.
  A section whose footage is all unusable falls back to official footage automatically.
- No intro: the video opens on the hook and the title is stamped after the first sentence (the old 4.5 s logo + 3.6 s
  title card delayed the story by 8 s). Automatic outro (6 s, logo + SUBSCRIBE, room for end-screen cards) from
  `assets/brand/outro_fufu.mp4` (not committed; cached as `*.ready.mp4`, delete that to rebuild).
- Automatic: karaoke captions (4 words at a time, spoken word in yellow); quiet music bed if `assets/music/` has
  tracks; light sharpening when footage is below 1440p; 3 s cuts that alternate between the ranges, with a slow zoom in/out; text cards, black frames and webcam faces are
  skipped; voice `am_puck` at speed 1.12 (pitch spread 4.6 semitones against 3.0 for the old `am_michael`), a pause
  after questions and "..."; whoosh at each section and pop on each reaction (synthesised); sliding yellow headings with a red bar, channel tag top-right, footage
  credit top-left, subscribe card. Do not change fonts/colours per video: consistency is the brand.
- Check ranges BEFORE building (the six-frame sheet misses most problems). One grid per range, time stamped:
  `ffmpeg -ss A -t LEN -i workspace/<id>/source.mp4 -vf "fps=1/5,scale=240:-1,drawtext=fontfile='C\:/Windows/Fonts/arialbd.ttf':text='%{eif\:t+A\:d}':fontcolor=yellow:fontsize=24,tile=10x2" -frames:v 1 grid.jpg`
  Review sites compare with older games (IGN's review showed GTA 4/5 bank heists with a "Grand Theft Auto V" label)
  and cut to the reviewer's webcam; split ranges around those seconds (each range at least 30 s).
- After building, open `final.sheet.jpg` and grab a few frames from `final.mp4`. Wrong game, a face, or broken
  frames -> fix the ranges and rebuild. A single glitch frame from the source's own transition is acceptable.
- Extra videos on a day that already has `<today>.json`: use another file name (`hidden-details.json`); never
  overwrite the dated script, the daily run uses it.

## 6a. AI clips: Fufu the mascot

- **Do not generate clips in the daily run, and never use the owner's work Gemini account** (owner's decision,
  26 Dec 2026). Use the moods already in `assets/brand/fufu/`: shock, point, facepalm, hype.
- New moods only when the owner supplies a clip or names a personal account to use. How the first four were made:
- One generation = 10 s = four reactions. Attach `assets/brand/chatgpt/logo_800.png` and prompt:
  "Animate this exact yellow furry mascot with the red and black gaming headset as a 2D cartoon character, same thick
  black outlines and flat cel shading. No logo, no text. Background: perfectly flat pure chroma key green (#00FF00), no
  shadows, no gradient. Locked camera, centered, waist up, margin on all sides, no controller. Four separate
  reactions, about two seconds each, returning to a neutral pose between them: 1) ... 2) ... 3) ... 4) ... Snappy,
  exaggerated cartoon timing. No dialogue, no music."
- Click "Download video" (lands in Downloads), make a frame grid with times, cut each reaction, name it by mood:
  `ffmpeg -ss A -to B -i raw.mp4 -an -vf "crop=760:720:200:0" -c:v h264_nvenc -cq 14 -pix_fmt yuv420p assets/brand/fufu/<mood>.mp4`
  (the crop is where he stands; keep 1-2.2 s each). Do not add `despill`: it turns yellow into orange.
- Useful next moods: talk, think, laugh, angry; then scared, money, sleepy, salute; then
  variants of the most used. Files are not committed (`*.mp4`).
- Never generate real people, or fake gameplay presented as real. Descriptions say voice and mascot are AI-made.

## 7. Thumbnails

Pick the candidate with real game footage (character, car, city). Never a real person's photo, a tweet, or a
text-heavy screenshot. Headline 2-3 words in caps. Shorts thumbnails cannot be set by API.

## 8. When something breaks

| Symptom | Cause / fix |
|---|---|
| `uploadLimitExceeded` (HTTP 400) | YouTube's own rolling-24-hour channel limit, separate from our 6/day counter. Uploads from the previous day's run still count until 24 h have passed, so a run earlier than yesterday's hits it. Wait and retry every 10 min; keep the daily run at a fixed time |
| "another clipper run is still going" | a run is active; wait. Stale python processes: kill them, the lock frees itself |
| `ModuleNotFoundError` | use `.venv\Scripts\python.exe`, not system Python |
| ffmpeg not found | refresh PATH (see task files) |
| voice-over "looks garbled" | rephrase that section into shorter sentences and rebuild |
| "Sign in to confirm your age" | that video needs `secrets/cookies.txt`; it is skipped, pick another source |
| "no music" | optional: add royalty-free tracks to `assets/music/` |
| "hi-res B-roll failed" | YouTube throttled; the low-bitrate copy was used. Rebuild later for full quality |
| `explain` log full of "Failed to read frame header" | shots with different codecs in one concat; fixed by normalising every range (`norm_*.mp4` cache next to the source). If it returns, delete that video's `norm_*` and `hq_*` files |
| "thumbnail refused" | custom thumbnails not enabled: youtube.com/features |
| "stats need read access" | run `python -m clipper auth` again |
| Whisper crash on exit | harmless; transcript is saved, the retry picks it up |
| Do not upgrade | `ctranslate2==4.5.0`, `onnxruntime-gpu==1.19.2`; install `kokoro-onnx` with `--no-deps` |

## 9. Changing the pipeline

Change code, run `ruff check .` and `pytest -q`, update this file and `docs/tasks/*.md` in the same commit, push.
The scheduled tasks read `docs/tasks/*.md` at run time, so the repo is the single source of truth.

## 10. Decisions and research (so nobody repeats them)

- No Anthropic API key, by choice: the assistant running the scheduled task picks clips and writes scripts.
- OpusClip / Vyro (ImagineArt): free tiers are watermarked, expire or need credit; OpusClip's API needs a paid
  plan. Not integrated. Fine for occasional manual use (a second opinion on clip picks, channel art).
- SupoClip (github.com/FujiwaraChoki/supoclip): needs Docker, Postgres, a web frontend and an OpenAI/Anthropic/
  Google key; noncommercial licence (individual creators allowed). Not installed; its clip-opening rules are in
  section 3.
- Real-ESRGAN upscaling: too heavy for the RTX 3050; `cas` sharpening is used instead.
- Reddit trends: blocked (403) for scripts; Rockstar Newswire is JS-only, so Rockstar's YouTube channel is used.
- Music: 12 tracks from the YouTube Audio Library channel in `assets/music/` (not committed). Scott Buckley tracks
  (track07, track08) may need credit in the description. Bandcamp "onemansymphony" had no usable licensed music.
- Brand (Dec 2026): logo and banner generated with ChatGPT (free plan, images only; no video on free), originals in
  `assets/brand/chatgpt/` (`logo_800.png` = profile picture, `banner_final.png` = banner shrunk into the 1235x338
  mobile safe area over a blurred copy). The intro/outro are those images animated with ffmpeg (zoom-in, white
  flash) over the old Gemini clips' audio. Since 26 Dec 2026 only the outro is used.
- Publishing (Dec 2026 data): days when 10-14 Shorts went public at once had medians of 10-444 views; days with 4-5
  mostly had about 1,000 or more. Not proof (the games also changed), but tell the user to publish at most 5 a day and never dump a backlog.
- Analytics so far: clips under 35 s get ~85% watched and the most views; T5G and DarkViperAU sources do best,
  Hazard and DubStepZz worst; "Concept" titles flop.
