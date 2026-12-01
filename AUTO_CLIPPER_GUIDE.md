# YouTube Shorts Auto-Clipper Guide

For a single video, the only input is its YouTube link. The pipeline finds clip moments, renders vertical Shorts, and generates the upload metadata automatically. It does not publish to YouTube; upload the finished MP4 files and copy their generated metadata when publishing.

## Create Shorts from one link

Install Python 3.11 (64-bit), then open a terminal in the downloaded project folder and run:

```powershell
py -3.11 -m pip install -r requirements.txt
```

The clipper uses the FFmpeg bundled with `imageio-ffmpeg` (or FFmpeg on `PATH`) and finds yt-dlp from the active Python installation or `PATH`.

1. Double-click **`make_shorts.bat`**.
2. Paste the YouTube video link.
3. Wait for processing to finish.

The output is saved under `generated_shorts/<channel>_<video>/`. Each Short uses a 9:16 stacked layout: gameplay fills the top 70%, and a zoomed, face-centered webcam fills the bottom 30%; the detected face is framed to occupy about 70% of that panel's height. Captions are smaller and positioned near the bottom of the gameplay panel. Clip sections use precise timestamp cuts to keep the burned-in captions aligned. Title and hashtag overlays are not burned into the video; they stay in the upload files. Gameplay reframing follows motion in the clip and eases between positions; the two sections meet without a divider. Each successfully rendered Short has a generated title, description, hashtags, and YouTube search tags. The output folder also contains:

When captions are available, local clip selection favors distinct high-energy phrases, an opening hook, and a payoff near the end of a clip. If captions are unavailable, it falls back to evenly spaced clips.

- `UPLOAD_READY.txt` — copy-ready captions per app (YouTube, TikTok, Instagram, X, Facebook/Threads, LinkedIn), a cover JPG, encore caption options, and YouTube tags.
- `UPLOAD_READY.json` — the same details in structured form.
- `POSTING_PLAN.txt` — suggested post times (generic defaults), Instagram trial-reel reminder, a 48-hour scoreboard table to fill in by hand, and encore notes.
- `Short_XX_cover.jpg` — thumbnail still from about 0:03 of that Short.

If YouTube captions are unavailable, clips are still generated, but caption-based moment selection and subtitles may be limited. If the source link cannot be read or required local tools are missing, the program reports the error instead of silently using placeholder video details.

## Optional ChatterMate AI

ChatterMate integration is temporarily disabled. The pipeline uses local keyword-based clip selection and metadata generation and does not read or send `CHATTERMATE_API_KEY`.

After the API issue is fixed, set `USE_CHATTERMATE_API = True` near the top of `auto_clipper_cli.py` to re-enable the integration. Then set `CHATTERMATE_API_KEY` in your Windows user environment and run `make_shorts.bat` as usual. Do not put the key in this folder, the batch file, or the Python source.

ChatterMate's developer API is early access and live access is enabled account by account. Review ChatterMate's current pricing and data handling before enabling it.

Clip Drop’s **ideas** are in the local files (native captions, cover still, staggered times, scoreboard sheet, encore text). There is no Pozy account and nothing is posted automatically. Upload the MP4s yourself.

---

## Where Are the Shorts Saved?

The generated videos and upload metadata are saved under `generated_shorts/<channel>_<video>/`.

Each generated Short is a ready-to-upload **1080×1920 MP4** (typically 45 seconds). Metadata is generated automatically, but publishing the MP4s to YouTube remains a separate step.
