import math, shutil, subprocess, uuid, zipfile
from pathlib import Path
from flask import Flask, render_template, request, jsonify, send_from_directory, abort

ROOT = Path(__file__).resolve().parent
UPLOADS, OUTPUTS = ROOT / "uploads", ROOT / "outputs"
UPLOADS.mkdir(exist_ok=True); OUTPUTS.mkdir(exist_ok=True)
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024**3
ALLOWED = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
CLIP_SECONDS, REMAINDER_MERGE_LIMIT = 80, 40

def executable(name):
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} was not found. Check that FFmpeg's bin folder is in PATH.")
    return found

def run_ffmpeg(args):
    p = subprocess.run([executable("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y"] + args,
                       capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError((p.stderr or "FFmpeg processing failed")[-1800:])

def duration_seconds(path):
    p = subprocess.run([executable("ffprobe"), "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                       capture_output=True, text=True)
    if p.returncode: raise RuntimeError("Could not read video duration.")
    return float(p.stdout.strip())

def vertical_filter():
    # Reference-style layout: preserve the entire source frame in the middle,
    # with a blurred, enlarged copy filling the 9:16 canvas behind it.
    return ("[0:v]split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,gblur=sigma=28[blur];"
            "[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fit];"
            "[blur][fit]overlay=(W-w)/2:(H-h)/2,setsar=1[v]")

def export_clip(src, out, start, length):
    run_ffmpeg(["-ss", f"{max(0,start):.3f}", "-i", str(src), "-t", f"{length:.3f}",
                "-filter_complex", vertical_filter(), "-map", "[v]", "-map", "0:a?",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)])

def split_ranges(duration):
    full = int(duration // CLIP_SECONDS)
    rem = round(duration - full * CLIP_SECONDS, 3)
    ranges = [(i * CLIP_SECONDS, CLIP_SECONDS) for i in range(full)]
    if rem > 0.05:
        if rem <= REMAINDER_MERGE_LIMIT and ranges:
            start, length = ranges[-1]
            ranges[-1] = (start, length + rem)
        else:
            ranges.append((full * CLIP_SECONDS, rem))
    if not ranges: ranges = [(0, duration)]
    return ranges

def activity_scores(src, duration):
    # Visual-motion heuristic, not semantic AI scene understanding.
    import cv2, numpy as np
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened(): raise RuntimeError("Could not analyse this video.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    actual = frames / fps if frames > 0 else duration
    step = max(10, CLIP_SECONDS / 2)
    starts = list(np.arange(0, max(0.01, actual - CLIP_SECONDS + .01), step)) or [0.0]
    scores = []
    for start in starts:
        prev, diffs, t = None, [], start
        while t < min(start + CLIP_SECONDS, actual):
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, frame = cap.read()
            if ok:
                gray = cv2.cvtColor(cv2.resize(frame, (160,90)), cv2.COLOR_BGR2GRAY)
                if prev is not None: diffs.append(float(cv2.absdiff(gray, prev).mean()))
                prev = gray
            t += 2
        scores.append((float(np.mean(diffs)) if diffs else 0, float(start)))
    cap.release()
    chosen = []
    for score, start in sorted(scores, reverse=True):
        if all(abs(start-old) >= CLIP_SECONDS*.75 for old in chosen):
            chosen.append(start)
        if len(chosen) >= 8: break
    return sorted(chosen)

@app.route("/")
def index(): return render_template("index.html")

@app.route("/process", methods=["POST"])
def process():
    try:
        if "video" not in request.files: return jsonify(error="Please choose a video."), 400
        f = request.files["video"]
        if not f.filename: return jsonify(error="Please choose a video."), 400
        ext = Path(f.filename).suffix.lower()
        if ext not in ALLOWED: return jsonify(error="Unsupported video format."), 400
        mode = request.form.get("mode", "both")
        count = max(1, min(8, int(request.form.get("highlight_count", "3"))))
        job = uuid.uuid4().hex[:12]; job_dir = OUTPUTS / job; job_dir.mkdir(parents=True)
        src = UPLOADS / f"{job}{ext}"; f.save(src)
        duration = duration_seconds(src)
        if duration <= 0: raise RuntimeError("Video duration could not be read.")
        clips = []
        if mode in ("split", "both"):
            folder = job_dir / "all_clips"; folder.mkdir()
            for i, (start, length) in enumerate(split_ranges(duration), 1):
                out = folder / f"clip_{i:03d}.mp4"; export_clip(src, out, start, length)
                clips.append({"name": out.name, "path": f"{job}/all_clips/{out.name}",
                              "kind": "Full video", "duration": round(length,2)})
        if mode in ("highlights", "both"):
            folder = job_dir / "highlights"; folder.mkdir()
            for i, start in enumerate(activity_scores(src, duration)[:count], 1):
                length = min(CLIP_SECONDS, duration-start)
                out = folder / f"highlight_{i:02d}.mp4"; export_clip(src, out, start, length)
                clips.append({"name": out.name, "path": f"{job}/highlights/{out.name}",
                              "kind": "Visual activity highlight", "duration": round(length,2)})
        zip_path = job_dir / "video_clips.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for p in job_dir.rglob("*.mp4"): z.write(p, p.relative_to(job_dir))
        return jsonify(job=job, duration=round(duration,1), clips=clips,
                       zip=f"/download/{job}/video_clips.zip")
    except Exception as e: return jsonify(error=str(e)), 500

@app.route("/download/<job>/<path:filename>")
def download(job, filename):
    folder = OUTPUTS / job
    target = (folder / filename).resolve()
    if folder.resolve() not in target.parents or not target.is_file(): abort(404)
    return send_from_directory(folder, filename, as_attachment=True)

@app.route("/preview/<job>/<path:filename>")
def preview(job, filename):
    folder = OUTPUTS / job
    target = (folder / filename).resolve()
    if folder.resolve() not in target.parents or not target.is_file(): abort(404)
    return send_from_directory(folder, filename, as_attachment=False, mimetype="video/mp4")

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
