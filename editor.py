
import os
import uuid
import subprocess
import json

UPLOAD_FOLDER = "uploads"
EXPORT_FOLDER = "exports"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(EXPORT_FOLDER, exist_ok=True)


def get_video_info(video_path):
    command = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        video_path
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=True
    )

    return json.loads(result.stdout)


def cut_video(video_path, start, duration):
    if not os.path.isfile(video_path):
        raise FileNotFoundError("Vidéo introuvable")

    if start < 0 or duration <= 0:
        raise ValueError("Durée ou position invalide")

    output_name = f"{uuid.uuid4().hex}.mp4"
    output_path = os.path.join(EXPORT_FOLDER, output_name)

    command = [
        "ffmpeg",
        "-y",
        "-ss", str(start),
        "-i", video_path,
        "-t", str(duration),
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-c:a", "aac",
        "-movflags", "+faststart",
        output_path
    ]

    subprocess.run(command, check=True)

    return output_path
