import asyncio
import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class MediaProbeResult:
    duration_sec: Optional[float]
    width: Optional[int]
    height: Optional[int]
    codec: Optional[str]
    container: Optional[str]


def is_ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def is_ffprobe_available() -> bool:
    return shutil.which("ffprobe") is not None


async def probe_video(file_path: Path) -> Optional[MediaProbeResult]:
    """Extract duration, resolution, codec, and container via ffprobe if installed."""
    if not is_ffprobe_available() or not file_path.exists():
        return None

    def _run() -> Optional[MediaProbeResult]:
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(file_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if proc.returncode != 0 or not proc.stdout.strip():
            return None

        data = json.loads(proc.stdout)
        fmt = data.get("format", {})
        streams = data.get("streams", [])
        v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})

        duration_raw = fmt.get("duration") or v_stream.get("duration")
        duration_sec = float(duration_raw) if duration_raw is not None else None
        width = int(v_stream["width"]) if v_stream.get("width") is not None else None
        height = int(v_stream["height"]) if v_stream.get("height") is not None else None
        codec = v_stream.get("codec_name")
        container = fmt.get("format_name")
        return MediaProbeResult(
            duration_sec=duration_sec,
            width=width,
            height=height,
            codec=codec,
            container=container,
        )

    return await asyncio.to_thread(_run)


async def extract_audio_chunks(
    file_path: Path,
    output_dir: Path,
    chunk_duration_sec: int = 600,
    total_duration_sec: Optional[float] = None,
) -> List[Tuple[Path, float]]:
    """
    Extract mono 16kHz MP3 audio and split into fixed-length chunks with exact offsets.
    Returns list of (chunk_path, offset_sec).
    """
    if not is_ffmpeg_available():
        raise RuntimeError("Chưa cài đặt ffmpeg trên hệ thống. Vui lòng cài ffmpeg để tách audio.")

    output_dir.mkdir(parents=True, exist_ok=True)
    if total_duration_sec is None:
        probe = await probe_video(file_path)
        total_duration_sec = probe.duration_sec if probe else None

    def _run() -> List[Tuple[Path, float]]:
        pattern = output_dir / "chunk_%03d.mp3"
        cmd = [
            "ffmpeg",
            "-y",
            "-i", str(file_path),
            "-vn",
            "-ac", "1",
            "-ar", "16000",
            "-b:a", "64k",
            "-f", "segment",
            "-segment_time", str(chunk_duration_sec),
            "-reset_timestamps", "1",
            str(pattern),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg tách audio thất bại: {proc.stderr[-300:]}")

        chunk_files = sorted(output_dir.glob("chunk_*.mp3"))
        if not chunk_files:
            raise RuntimeError("Không tạo được file audio chunk từ video.")

        result: List[Tuple[Path, float]] = []
        for idx, chunk_path in enumerate(chunk_files):
            offset = float(idx * chunk_duration_sec)
            if total_duration_sec is not None and offset > total_duration_sec:
                break
            result.append((chunk_path, offset))
        return result

    return await asyncio.to_thread(_run)
