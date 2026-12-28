
import os
import uuid
import re
import subprocess
import imageio_ffmpeg

UPLOAD_FOLDER = "uploads"
EXPORT_FOLDER = "exports"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(EXPORT_FOLDER, exist_ok=True)

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def get_video_info(video_path):
    if not os.path.isfile(video_path):
        raise FileNotFoundError("Vidéo introuvable")

    result = subprocess.run(
        [FFMPEG, "-i", video_path],
        capture_output=True,
        text=True
    )

    output = result.stderr or result.stdout

    match = re.search(
        r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)",
        output
    )

    if not match:
        raise ValueError("Impossible de lire les informations de la vidéo")

    heures = int(match.group(1))
    minutes = int(match.group(2))
    secondes = float(match.group(3))

    duree = heures * 3600 + minutes * 60 + secondes

    return {
        "format": {
            "duration": duree
        }
    }


def cut_video(video_path, start, duration):
    if not os.path.isfile(video_path):
        raise FileNotFoundError("Vidéo introuvable")

    if start < 0 or duration <= 0:
        raise ValueError("Durée ou position invalide")

    output_name = f"{uuid.uuid4().hex}.mp4"
    output_path = os.path.join(EXPORT_FOLDER, output_name)

    command = [
        FFMPEG,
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
