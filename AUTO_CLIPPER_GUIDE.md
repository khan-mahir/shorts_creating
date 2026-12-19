# YouTube Shorts Auto-Clipper Guide

The pipeline uses a YouTube link and video type to find clip moments, render vertical Shorts, and generate upload metadata. Use the separate uploader below to schedule the finished MP4s on YouTube, Facebook, and Instagram.

## Create Shorts from one link

Install Python 3.11 (64-bit), then open a terminal in the downloaded project folder and run:

```powershell
py -3.11 -m pip install -r requirements.txt
```

The clipper uses the FFmpeg bundled with `imageio-ffmpeg` (or FFmpeg on `PATH`) and finds yt-dlp from the active Python installation or `PATH`.

1. Double-click **`make_shorts.bat`**.
2. Paste the YouTube video link and press Enter.
3. Type the video type and press Enter. Press Enter on a blank line to use Gaming Stream.
4. Wait for processing to finish.

Gaming Stream uses the 9:16 split-screen layout with motion-tracked gameplay above a zoomed facecam. Stream, Football, Anime, and any other video type use a single centered crop that fills the 9:16 screen. Both layouts use the same moment selection and burned-in captions. The output is saved under `generated_shorts/<channel>_<video>/` with a title, description, hashtags, and YouTube search tags for each rendered Short.

New clips use English titles, upload captions, and on-screen subtitles. The clipper tries YouTube's English caption tracks first. If it can only download a native-language track, the installed local Ollama model can translate the lines used in the selected clips. When there is no usable English subtitle text, the clip still gets an English title and upload captions.

The clipper scans the whole video using a temporary low-resolution copy. It looks for action or a setup near the opening and a payoff near the end. Motion, audio peaks, spoken reactions, and captioned sounds such as laughter or gasps help it spot funny and surprising moments.

The clipper scans the entire source using a temporary low-resolution preview, audio peaks and available captions. If the preview fails, it scores dialogue and captioned reactions across the full timeline. It finishes scoring before downloading any high-quality segment, then chooses the highest-scoring combination of up to two distinct, non-overlapping 45-46 second windows. Both can come from late in the video.

Each winner gets one export attempt. Insufficient qualifying moments, failed exports or review rejections can leave one or zero clips. The console reports each shortfall. There are no retries, replacements or reserve videos. Only approved MP4s and their upload metadata remain. The review report can also describe rejected attempts.

The output folder also contains these files.

- `UPLOAD_READY.txt` — copy-ready captions per app (YouTube, TikTok, Instagram, X, Facebook/Threads, LinkedIn), encore caption options, and YouTube tags.
- `UPLOAD_READY.json` — the same details in structured form.
- `POSTING_PLAN.txt` — suggested post times (generic defaults), Instagram trial-reel reminder, a 24- and 72-hour scoreboard table to fill in by hand, and encore notes.
- `CLIP_REVIEW.txt` — ranked review of the rendered clips. Each clip gets a **Ready**, **Needs an edit**, or **Skip** verdict with a reason and a suggested edit when there is an issue.
- `CLIP_SELECTION.json` — the automatic Ready list used by the uploader.

### Review clip quality

The fast review checks the finished MP4s for playback problems, audio peaks, a slow opening, and activity late in the clip. It also flags possible framing problems such as persistent dark borders, checks reading speed for newly rendered subtitles, and groups near-duplicate footage so the better cut appears ahead of the duplicate.

The clipper automatically limits audio peaks and adjusts subtitle timing during rendering. New gaming batches retain full length and use the source facecam when detected. A two-second hook and highlighted words use available captions. The edit can remove a short silence in sync, zoom on a loud moment and blend back to the opening frame. No commentary is added. See TOP_2.txt for the approved picks.

In explicit auto-edit mode, it tries a shorter cut when it can identify a stronger opening and later action. Each edit gets a fresh review. The clipper keeps improvements and stops on approval, a flat or falling score, no viable cut, or three edits. It marks the best usable version Ready and records fallback decisions in CLIP_REVIEW.txt. Invalid or duplicate exports remain excluded. The prior export is saved under `_before_editorial_edits`. Select the batch in `publish_shorts.bat` to load up to two current **Ready** clips. The uploader asks you to confirm the posting schedule.

To try editorial cuts on an existing batch, run `py -3.11 -B -X utf8 auto_clipper_cli.py --auto-edit-folder "generated_shorts\your_batch"`. Current approvals are retained for unchanged exports, and files tied to saved publishing jobs are protected from replacement.

To apply these fixes to a previously generated batch, run `py -3.11 -B -X utf8 auto_clipper_cli.py --repair-folder "generated_shorts\your_batch"`. This uses the saved source timestamps and posting text, then reviews the repaired exports in the same batch folder. Clips already approved are excluded from the repair batch. Older batches default to the Gaming Stream layout. Pass `--video-type Stream` for a full-screen crop.

Ollama is optional. To enable local subtitle translation and editorial review, install [Ollama for Windows](https://ollama.com/download/windows) and download the model once with `ollama pull qwen3-vl:2b-instruct`. The clipper starts the installed local service when needed. Qwen reviews borderline clips using sampled frames and available spoken captions. The images are kept in memory. If Ollama is unavailable or a verdict is inconclusive, the fast checks can still approve clear passes.

To review an existing batch without downloading or recutting the source, run:

```powershell
py -3.11 -B -X utf8 auto_clipper_cli.py --review-folder "generated_shorts\your_batch"
```

Rerun the review after replacing or editing an MP4 so the new export can receive its own verdict. In an existing folder, editorial feedback can use visible subtitles in sampled frames. Timed source dialogue is available during new renders. Editorial review can take several minutes per borderline clip on a CPU.

If YouTube captions are unavailable, clips are still generated, but caption-based moment selection and subtitles may be limited. If the source link cannot be read or required local tools are missing, the program reports the error instead of silently using placeholder video details.

## Optional ChatterMate AI

ChatterMate integration is temporarily disabled. Clip selection and metadata generation run locally without a ChatterMate key.

After the API issue is fixed, set `USE_CHATTERMATE_API = True` near the top of `auto_clipper_cli.py` to re-enable the integration. Then set `CHATTERMATE_API_KEY` in your Windows user environment and run `make_shorts.bat` as usual. Do not put the key in this folder, the batch file, or the Python source.

ChatterMate's developer API is early access and live access is enabled account by account. Review ChatterMate's current pricing and data handling before enabling it.

Clip Drop's ideas are in the local files (native captions, staggered times, scoreboard sheet, encore text). Run the uploader when you're ready to review and schedule a batch.

---

## Where Are the Shorts Saved?

The generated videos and upload metadata are saved under `generated_shorts/<channel>_<video>/`. If you process the same source again, the clipper creates a numbered folder so you can review the new batch on its own.

Each generated Short is a ready-to-upload **1080×1920 MP4** (45–46 seconds for new batches).

## Schedule YouTube Shorts, Facebook Reels, and Instagram Reels

Double-click **`publish_shorts.bat`** to open the uploader. It runs on Python 3.11 using the standard library.

### Connect your accounts

1. **YouTube.** Create or select a Google Cloud project, enable **YouTube Data API v3**, and configure the OAuth consent screen. If the app is in Testing, add your Google account as a test user. Create an OAuth client of type **Desktop app** and download its JSON to a private folder. In the uploader, choose **Connect YouTube**, give it the path to that file, sign in through Google, and confirm the channel shown. Google refresh tokens for external apps in Testing expire after seven days. [Google desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app) · [Google token expiration](https://developers.google.com/identity/protocols/oauth2#expiration)
2. **Facebook.** Use a Meta developer app with access to your Page. Choose **Connect Facebook** in the uploader. In Graph API Explorer, select that app, generate a **User Access Token** with `pages_show_list`, `pages_read_engagement`, and `pages_manage_posts`, and authorize the Page through Meta. Paste the token into the hidden prompt and select the Page. The optional long-lived token exchange uses your App ID and App Secret locally and stores the resulting Page token. Meta's app mode, permissions, and your Page access determine which Pages you can connect. [Graph API Explorer](https://developers.facebook.com/tools/explorer/) · [Meta Reels API](https://developers.secure.facebook.com/docs/graph-api/reference/page/video_reels/)
3. **Instagram.** Link an Instagram Business or Creator account to your Facebook Page. In the Meta developer app dashboard, open **Use cases**, add or customize **Manage messaging & content on Instagram**, and choose **API setup with Facebook login**. Open **Permissions and features** in that use case and add `instagram_basic` and `instagram_content_publish`. Then choose **Connect Instagram** in the uploader. In Graph API Explorer, select the same app and generate a **User Access Token** with `pages_show_list`, `pages_read_engagement`, `instagram_basic`, and `instagram_content_publish`. Authorize the linked Page. Paste the token into the hidden prompt, select that Page, and confirm the Instagram handle. Meta may require additional permissions for access granted through Business Manager. [Meta Instagram publishing guide](https://developers.facebook.com/documentation/instagram-platform/content-publishing)

Keep the Google client JSON and Meta app credentials private. The uploader keeps account credentials and saved batches under `%LOCALAPPDATA%\GTA6 Shorts Uploader`. Reconnect through the same menu if a token expires or is revoked.

If Meta's Page list is empty, open **Accounts → Pages** in Meta Business Suite and click your Page. Paste the numeric Page ID from its details, or paste the selected Page's Business Suite link if it includes `selected_asset_id=` or `asset_id=`. The lookup uses your existing User Access Token and requires Meta to issue a token for that Page. [Business Suite Pages](https://business.facebook.com/latest/settings/pages) · [Meta's direct Page lookup](https://www.postman.com/meta/facebook/request/tass6hw/get-specific-page-access-token)

### Schedule a single clip or a batch

1. Choose **Schedule a clip or folder** and, if multiple accounts are connected, choose the destinations. Pick a generated folder or enter the path to an MP4 or folder. To add Instagram for clips already scheduled elsewhere, select **Instagram** by itself.
2. Enter a publish time in Dhaka time using `YYYY-MM-DD HH:MM`. For a batch, provide separate times or a gap in minutes. Leave the gap blank for one clip per day, or enter `0` for a shared time. Leave extra time for large batches to upload before the first scheduled post.
3. For reviewed batches, the uploader ranks current Ready clips by review order and opening activity and loads up to two. Folder selection requires completed review. For optional Asia/Dhaka trials choose one platform at a time. YouTube uses 14:00 and 21:00, Facebook 16:00 and 22:00, and Instagram 13:00 and 21:00. It uses `UPLOAD_READY.json` for titles and captions. For MP4s without metadata, enter your own text. Review the destination accounts and preview, enter a clip number to make edits, and press **S** to submit.
4. For **YouTube and Facebook**, **Scheduled** means the API confirmed a schedule and the video processed. You can refresh an **Unverified** status through **Saved batches, status, and retry** or check YouTube Studio or Meta Business Suite.
5. For **Instagram**, the uploader saves the jobs locally and starts the queue. It begins preparing each Reel about 10 minutes before its publish time and sends the publish request when the Reel is ready and due. Keep the uploader window open, the PC awake, and the MP4s available. Press **Ctrl+C** to return to the menu. Choose **Run Instagram queue** to resume saved Instagram jobs, including any that became overdue while the queue was stopped. A Reel marked **Published** was confirmed by Meta.

If Instagram returns a transfer processing error, leave the queue running. It checks the existing upload once a minute for five minutes. It can start up to three replacement sessions for unconfirmed transfers, expired sessions, or error 2207032. If retries run out, check your Instagram profile before retrying the affected batch. To avoid publishing unrelated overdue clips, use **Saved batches, status, and retry**, select the batch, then choose **Retry failed Instagram Reels in this batch**.

**Saved batches, status, and retry** lists unresolved errors and unverified jobs by destination. The uploader retries temporary transfer failures up to three times. It drops recognized quota or upload-limit failures from retry processing for that destination. Instagram checks the local history for identical files on the same account and can recreate a failed container after error 2207032. Keep the original MP4 available until uploads finish. If a YouTube session expires after a transfer attempt, check YouTube Studio before creating a new job.
