"""video.mp4 + score.wav -> film.mp4. python mux.py"""
import pathlib, subprocess, imageio_ffmpeg
H = pathlib.Path(__file__).resolve().parent
subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(H / "video.mp4"), "-i", str(H / "score.wav"),
    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(H / "film.mp4")], check=True)
print("film.mp4", round((H / "film.mp4").stat().st_size / 1e6, 1), "MB")
