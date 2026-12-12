import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.services.media.ffmpeg_service import extract_audio_chunks, is_ffmpeg_available, probe_video


def format_srt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours = ms_total // 3_600_000
    minutes = (ms_total % 3_600_000) // 60_000
    secs = (ms_total % 60_000) // 1000
    millis = ms_total % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def format_vtt_timestamp(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours = ms_total // 3_600_000
    minutes = (ms_total % 3_600_000) // 60_000
    secs = (ms_total % 60_000) // 1000
    millis = ms_total % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def segments_to_srt(segments: List[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for idx, seg in enumerate(segments, start=1):
        start = format_srt_timestamp(float(seg.get("start", 0.0)))
        end = format_srt_timestamp(float(seg.get("end", 0.0)))
        text = str(seg.get("text", "")).strip()
        if not text:
            continue
        lines.append(f"{idx}\n{start} --> {end}\n{text}\n")
    return "\n".join(lines).strip() + ("\n" if lines else "")


def segments_to_vtt(segments: List[Dict[str, Any]]) -> str:
    lines: List[str] = ["WEBVTT", ""]
    for seg in segments:
        start = format_vtt_timestamp(float(seg.get("start", 0.0)))
        end = format_vtt_timestamp(float(seg.get("end", 0.0)))
        text = str(seg.get("text", "")).strip()
        if not text:
            continue
        lines.append(f"{start} --> {end}\n{text}\n")
    return "\n".join(lines).strip() + "\n"


async def _transcribe_chunk_fireworks(chunk_path: Path, language: str, offset_sec: float) -> List[Dict[str, Any]]:
    url = "https://audio-prod.us-virginia-1.direct.fireworks.ai/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.ASR_API_KEY}"}
    data: Dict[str, Any] = {
        "model": "whisper-v3",
        "response_format": "verbose_json",
        "timestamp_granularities[]": "segment",
    }
    if language and language != "auto":
        data["language"] = language

    async with httpx.AsyncClient(timeout=180.0) as client:
        with open(chunk_path, "rb") as f:
            resp = await client.post(url, headers=headers, data=data, files={"file": (chunk_path.name, f, "audio/mpeg")})
        resp.raise_for_status()
        payload = resp.json()

    segments: List[Dict[str, Any]] = []
    for seg in payload.get("segments", []):
        segments.append({
            "start": float(seg.get("start", 0.0)) + offset_sec,
            "end": float(seg.get("end", 0.0)) + offset_sec,
            "text": str(seg.get("text", "")).strip(),
        })
    if not segments and payload.get("text"):
        segments.append({"start": offset_sec, "end": offset_sec + 5.0, "text": str(payload["text"]).strip()})
    return segments


async def _transcribe_chunk_deepgram(chunk_path: Path, language: str, offset_sec: float) -> List[Dict[str, Any]]:
    params: Dict[str, Any] = {"model": "nova-2", "smart_format": "true", "utterances": "true"}
    if language and language != "auto":
        params["language"] = language
    headers = {
        "Authorization": f"Token {settings.ASR_API_KEY}",
        "Content-Type": "audio/mpeg",
    }
    async with httpx.AsyncClient(timeout=180.0) as client:
        audio_bytes = chunk_path.read_bytes()
        resp = await client.post("https://api.deepgram.com/v1/listen", params=params, headers=headers, content=audio_bytes)
        resp.raise_for_status()
        payload = resp.json()

    segments: List[Dict[str, Any]] = []
    utterances = payload.get("results", {}).get("utterances", [])
    for utt in utterances:
        segments.append({
            "start": float(utt.get("start", 0.0)) + offset_sec,
            "end": float(utt.get("end", 0.0)) + offset_sec,
            "text": str(utt.get("transcript", "")).strip(),
        })
    if not segments:
        alt = (
            payload.get("results", {})
            .get("channels", [{}])[0]
            .get("alternatives", [{}])[0]
            .get("transcript", "")
        )
        if alt:
            segments.append({"start": offset_sec, "end": offset_sec + 5.0, "text": alt.strip()})
    return segments


async def transcribe_video(
    video_path: Path,
    fingerprint: str,
    language: str = "vi",
    duration_sec: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Transcribe video audio into .srt and .vtt with fingerprint caching.
    Falls back cleanly when ASR API key or ffmpeg is not configured.
    """
    settings.transcripts_path.mkdir(parents=True, exist_ok=True)
    cache_json = settings.transcripts_path / f"{fingerprint}.json"
    srt_path = settings.transcripts_path / f"{fingerprint}.srt"
    vtt_path = settings.transcripts_path / f"{fingerprint}.vtt"

    if cache_json.exists() and srt_path.exists():
        cached = json.loads(cache_json.read_text(encoding="utf-8"))
        return {
            "cached": True,
            "manual_fallback": False,
            "transcript_path": f"transcripts/{cache_json.name}",
            "subtitle_path": f"transcripts/{srt_path.name}",
            "vtt_path": f"transcripts/{vtt_path.name}",
            "text": cached.get("text", ""),
            "segments": cached.get("segments", []),
        }

    provider = (settings.ASR_PROVIDER or "none").lower()
    if provider == "none" or not settings.ASR_API_KEY:
        return {
            "cached": False,
            "manual_fallback": True,
            "message": "Chưa cấu hình ASR API key (ASR_PROVIDER/ASR_API_KEY). Bạn vẫn có thể nhập phụ đề và metadata thủ công.",
            "text": "",
            "segments": [],
        }

    if not is_ffmpeg_available():
        return {
            "cached": False,
            "manual_fallback": True,
            "message": "Chưa cài đặt ffmpeg trên máy nên không thể tách audio tự động. Bạn vẫn có thể upload thủ công.",
            "text": "",
            "segments": [],
        }

    if duration_sec is None:
        probe = await probe_video(video_path)
        duration_sec = probe.duration_sec if probe else None

    if duration_sec is not None and duration_sec > settings.MAX_ASR_MINUTES_PER_VIDEO * 60:
        raise ValueError(
            f"Video dài {int(duration_sec // 60)} phút, vượt quá giới hạn kiểm soát chi phí ({settings.MAX_ASR_MINUTES_PER_VIDEO} phút)."
        )

    tmp_dir = Path(tempfile.mkdtemp(prefix="ytap_asr_"))
    try:
        chunks = await extract_audio_chunks(video_path, tmp_dir, chunk_duration_sec=600, total_duration_sec=duration_sec)
        all_segments: List[Dict[str, Any]] = []
        for chunk_path, offset_sec in chunks:
            if provider == "fireworks":
                segs = await _transcribe_chunk_fireworks(chunk_path, language, offset_sec)
            elif provider == "deepgram":
                segs = await _transcribe_chunk_deepgram(chunk_path, language, offset_sec)
            else:
                raise ValueError(f"ASR_PROVIDER không được hỗ trợ: {provider}")
            all_segments.extend(segs)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    full_text = " ".join(s["text"] for s in all_segments if s.get("text")).strip()
    srt_content = segments_to_srt(all_segments)
    vtt_content = segments_to_vtt(all_segments)

    cache_json.write_text(
        json.dumps({"language": language, "text": full_text, "segments": all_segments}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    srt_path.write_text(srt_content, encoding="utf-8")
    vtt_path.write_text(vtt_content, encoding="utf-8")

    return {
        "cached": False,
        "manual_fallback": False,
        "transcript_path": f"transcripts/{cache_json.name}",
        "subtitle_path": f"transcripts/{srt_path.name}",
        "vtt_path": f"transcripts/{vtt_path.name}",
        "text": full_text,
        "segments": all_segments,
    }
