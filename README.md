# ClipForge Studio v2

Local Flask video cutter with preview, individual downloads, ZIP download, and portrait 9:16 output.

## What's new
- Each generated clip can be previewed in the browser before downloading.
- Download clips individually or download all generated clips in one ZIP.
- Portrait output is 1080x1920. The complete source frame stays visible in the center, while an enlarged blurred copy fills the top and bottom. This avoids cutting off the left/right sides.
- Full-video split uses 80-second chunks with smart remainder handling:
  - remainder 1–40 seconds: append it to the previous full clip (so the last clip is 81–120 seconds).
  - remainder over 40 seconds: create a final remainder clip.
  - If the source is shorter than 80 seconds, one clip is created.
- Highlight mode still uses visual-motion scoring. It is not semantic AI and may not select story-important moments.

## Windows / VS Code
1. Extract this ZIP and open the folder in VS Code.
2. In PowerShell, create/activate your environment if not already present:
   ```powershell
   py -3 -m venv .venv
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Make sure FFmpeg and ffprobe are on PATH. If FFmpeg is already extracted in your Downloads folder, use this in the same terminal (adjust only if your folder differs):
   ```powershell
   $env:PATH = "C:\Users\laxman\Downloads\ffmpeg-9.1-essentials_build\ffmpeg-9.1-essentials_build\bin;" + $env:PATH
   ```
4. Start:
   ```powershell
   python app.py
   ```
5. Open `http://127.0.0.1:5000`.

Keep the terminal open while using the website. The FFmpeg PATH command must be run again in a new terminal unless you add that folder to Windows PATH permanently.

## Storage
The app stores uploaded sources in `uploads/` and generated clips in `outputs/`. Video output can take substantially more disk space than the small FFmpeg download. Delete old job folders when you no longer need them. Keep enough free space for the source and rendered clips.

## Notes
- 8 GB maximum upload size configured.
- Supported extensions: MP4, MOV, MKV, AVI, WEBM, M4V.
- Portrait conversion uses a blurred background, not face tracking.
- Only process videos you own or have permission to edit.
