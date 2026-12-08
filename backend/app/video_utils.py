from pathlib import Path
import shutil
import subprocess
import cv2
import numpy as np


class BrowserVideoWriter:
    """Grava vídeos MP4 compatíveis com navegadores (H.264/yuv420p) usando ffmpeg."""

    def __init__(self, output_path: Path, fps: float, width: int, height: int):
        self.output_path = Path(output_path)
        self.fps = max(1.0, float(fps or 25.0))
        # H.264 yuv420p exige dimensões pares
        self.width = width - (width % 2)
        self.height = height - (height % 2)
        self._proc = None
        self._cv_writer = None
        self._codec = "unknown"

        self._init_writer()

    def _init_writer(self):
        ffmpeg_exe = shutil.which("ffmpeg")
        if not ffmpeg_exe:
            try:
                import imageio_ffmpeg

                ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            except Exception:
                ffmpeg_exe = None

        if ffmpeg_exe:
            cmd = [
                ffmpeg_exe,
                "-y",
                "-loglevel",
                "error",
                "-f",
                "rawvideo",
                "-vcodec",
                "rawvideo",
                "-pix_fmt",
                "bgr24",
                "-s",
                f"{self.width}x{self.height}",
                "-r",
                f"{self.fps:.3f}",
                "-i",
                "-",
                "-an",
                "-vcodec",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(self.output_path),
            ]
            try:
                self._proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self._codec = "h264-ffmpeg"
                return
            except Exception:
                self._proc = None

        # Fallback OpenCV
        for fourcc_name in ("avc1", "H264", "mp4v"):
            writer = cv2.VideoWriter(
                str(self.output_path),
                cv2.VideoWriter_fourcc(*fourcc_name),
                self.fps,
                (self.width, self.height),
            )
            if writer.isOpened():
                self._cv_writer = writer
                self._codec = fourcc_name
                return

        raise RuntimeError(
            f"Não foi possível inicializar o gravador de vídeo para {self.output_path}"
        )

    def write(self, frame: np.ndarray):
        if frame.shape[1] != self.width or frame.shape[0] != self.height:
            frame = cv2.resize(frame, (self.width, self.height))

        if self._proc is not None and self._proc.stdin is not None:
            self._proc.stdin.write(frame.tobytes())
        elif self._cv_writer is not None:
            self._cv_writer.write(frame)

    def release(self):
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
                self._proc.wait(timeout=120)
            finally:
                self._proc = None
        if self._cv_writer is not None:
            self._cv_writer.release()
            self._cv_writer = None
