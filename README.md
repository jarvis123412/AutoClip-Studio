# AutoClip Studio

A local-first web app that splits a video into fixed-length MP4 clips, overlays `PART 1`, `PART 2`, etc., and packages all clips into one ZIP.

## Requirements

- Python 3.10+
- Node.js 18+
- FFmpeg and FFprobe installed and available on PATH
- For YouTube URL input: `yt-dlp` (installed by `pip install -r backend/requirements.txt`)

Only process videos you own or are authorized to download and edit. YouTube URL processing is subject to YouTube's terms and the video's rights restrictions. The upload workflow is available for files you are authorized to use.

## 1. Install FFmpeg

### Windows
1. Install FFmpeg from https://ffmpeg.org/download.html (or use `winget install Gyan.FFmpeg`).
2. Ensure the FFmpeg `bin` folder is on PATH.
3. Open a new PowerShell window and verify:
   ```powershell
   ffmpeg -version
   ffprobe -version
   ```

### macOS
```bash
brew install ffmpeg
```

### Ubuntu/Debian
```bash
sudo apt update
sudo apt install ffmpeg
```

## 2. Start the backend

Open a terminal in this project folder:

```bash
cd backend
python -m venv .venv
```

Windows PowerShell:
```powershell
.venv\Scripts\Activate.ps1
```

macOS/Linux:
```bash
source .venv/bin/activate
```

Install and run:
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Backend API: http://127.0.0.1:8000  
API docs: http://127.0.0.1:8000/docs

## 3. Start the frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite (usually http://localhost:5173).

## 4. Use it

1. Choose **YouTube link** or **Upload video**.
2. Enter a YouTube URL you are authorized to process, or choose a local video file.
3. Choose a clip duration (default 50 seconds).
4. Choose the label position.
5. Click **Generate clips**.
6. Wait for processing to finish, then click **Download all (.zip)**.

The output ZIP contains `part_001.mp4`, `part_002.mp4`, etc. A `README.txt` inside the ZIP lists the generated clips.

## Configuration

Optional backend environment variables:

- `AUTOCLIP_DATA_DIR`: working/output directory (default: `backend/data`)
- `AUTOCLIP_MAX_UPLOAD_MB`: upload size limit (default: `2048`)
- `AUTOCLIP_MAX_VIDEO_SECONDS`: maximum input duration (default: `21600`, six hours)

PowerShell example:
```powershell
$env:AUTOCLIP_MAX_UPLOAD_MB="4096"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Deploy later

This project is intentionally local-first. For public deployment, do not expose the development server as-is. Add authentication, per-user job isolation, storage quotas, rate limits, HTTPS, a durable job queue (Redis + Celery/RQ), object storage, and automatic cleanup. Long video jobs should run on a worker with FFmpeg installed. The current in-memory job registry is designed for one local user and resets when the backend restarts.

## Notes / limitations

- Clips are split by elapsed time, not by scene or speech boundaries.
- Each clip is re-encoded to H.264/AAC for consistent MP4 output; processing time depends on video length and hardware.
- Original aspect ratio and resolution are preserved. The label is an overlay, not a permanent edit to the source.
- This starter app does not bypass DRM, private-video access controls, age restrictions, or other restrictions.
