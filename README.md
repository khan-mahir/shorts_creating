# Shorts creator and uploader

Generate vertical MP4 clips from a YouTube link, review the exports, and schedule approved clips on your own YouTube, Facebook, or Instagram account.

## Windows setup

Extract the repository into a writable folder. Install 64-bit Python 3.11 with the Python launcher. Open PowerShell in the project folder and run these commands once.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest
```

Double-click **make_shorts.bat**, paste the video link and select a layout. Check the output in **generated_shorts**. If you move the project, recreate the virtual environment in its new location.

## macOS and Linux

Use a Python 3.11 installation with virtual environment support. Run these commands from the project folder.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest
.venv/bin/python auto_clipper_cli.py
.venv/bin/python publish_shorts.py
```

The two Python programs run independently. If the bundled FFmpeg is unavailable, install an FFmpeg build with libx264 and the subtitles filter on your PATH.

## Optional services

For local translation and editorial review, install Ollama and run `ollama pull qwen3-vl:2b-instruct`. Clip creation also works without Ollama.

For posting, open **publish_shorts.bat** or run the Python uploader. Connect your own accounts using the [account setup guide](AUTO_CLIPPER_GUIDE.md#connect-your-accounts). Keep credentials private. Saved accounts and posting jobs live in the **GTA6 Shorts Uploader** folder under Windows Local AppData or your home directory on macOS and Linux.

All posting times use **Dhaka time (UTC+6)**. Check the preview before pressing **S**. Keep the Instagram queue running and the computer awake. Resuming a queue can publish overdue Reels.
