import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings


def parse_timestamp_to_seconds(ts: str) -> Optional[float]:
    parts = ts.strip().split(":")
    try:
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    except ValueError:
        return None
    return None


def filter_chapters_by_duration(
    chapters: List[Dict[str, Any]],
    duration_sec: Optional[float],
) -> List[Dict[str, Any]]:
    """Keep only valid chapters whose timestamp is <= video duration_sec."""
    valid: List[Dict[str, Any]] = []
    for ch in chapters:
        ts = str(ch.get("timestamp", "")).strip()
        label = str(ch.get("label", "")).strip()
        if not ts or not label:
            continue
        sec = parse_timestamp_to_seconds(ts)
        if sec is None or sec < 0:
            continue
        if duration_sec is not None and sec > duration_sec:
            continue
        valid.append({"timestamp": ts, "label": label})
    return valid


def _manual_fallback_options(
    title: str,
    video_format: str,
    transcript_text: str,
    duration_sec: Optional[float],
) -> List[Dict[str, Any]]:
    base = (title or "Video mới").strip()[:80]
    snippet = transcript_text[:300].strip() if transcript_text else ""
    is_short = video_format.upper() == "SHORT"
    default_tags = ["YouTube", "Shorts"] if is_short else ["YouTube", "Video"]
    chapters = [{"timestamp": "00:00", "label": "Mở đầu"}]
    chapters = filter_chapters_by_duration(chapters, duration_sec)

    return [
        {
            "title": base[:100],
            "description": (f"{snippet}\n\n#Shorts" if is_short else snippet or base)[:5000],
            "tags": default_tags,
            "chapters": chapters,
        },
        {
            "title": f"{base} | Tổng hợp chi tiết"[:100],
            "description": f"{base}\n\n{snippet}".strip()[:5000],
            "tags": default_tags + ["Chia sẻ"],
            "chapters": chapters,
        },
        {
            "title": (f"{base} #Shorts" if is_short and "#shorts" not in base.lower() else f"Hướng dẫn: {base}")[:100],
            "description": f"Nội dung chính: {base}".strip()[:5000],
            "tags": default_tags + ["Hướng dẫn"],
            "chapters": chapters,
        },
    ]


async def _call_llm_for_options(
    title: str,
    video_format: str,
    transcript_text: str,
    language: str,
    duration_sec: Optional[float],
) -> List[Dict[str, Any]]:
    provider = settings.LLM_PROVIDER.lower()
    prompt = (
        f"Bạn là trợ lý biên tập YouTube. Hãy tạo đúng 3 phương án metadata khác nhau bằng ngôn ngữ '{language}' "
        f"cho định dạng '{video_format}'. Trả về JSON thuần dạng object {{\"options\": [{{\"title\": str, "
        f"\"description\": str, \"tags\": [str], \"chapters\": [{{\"timestamp\": \"MM:SS\", \"label\": str}}]}}]}}. "
        f"Tiêu đề gốc: {title}. Thời lượng (giây): {duration_sec or 'không rõ'}. "
        f"Transcript: {transcript_text[:4000]}"
    )

    if provider in ("openai", "fireworks"):
        base_url = (
            "https://api.fireworks.ai/inference/v1/chat/completions"
            if provider == "fireworks"
            else "https://api.openai.com/v1/chat/completions"
        )
        model = settings.LLM_MODEL or ("accounts/fireworks/models/llama-v3p1-70b-instruct" if provider == "fireworks" else "gpt-4o-mini")
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                base_url,
                headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
    elif provider == "gemini":
        model = settings.LLM_MODEL or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={settings.LLM_API_KEY}"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                url,
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json"},
                },
            )
            resp.raise_for_status()
            content = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    else:
        raise ValueError(f"LLM_PROVIDER không được hỗ trợ: {provider}")

    match = re.search(r"\{.*\}", content, re.DOTALL)
    parsed = json.loads(match.group(0) if match else content)
    options = parsed.get("options", [])[:3]
    sanitized: List[Dict[str, Any]] = []
    for opt in options:
        sanitized.append({
            "title": str(opt.get("title", title))[:100],
            "description": str(opt.get("description", ""))[:5000],
            "tags": [str(t).strip() for t in opt.get("tags", []) if str(t).strip()][:20],
            "chapters": filter_chapters_by_duration(opt.get("chapters", []), duration_sec),
        })
    return sanitized


async def generate_metadata_options(
    title: str,
    fingerprint: str,
    transcript_text: str = "",
    video_format: str = "VIDEO",
    language: str = "vi",
    duration_sec: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Generate 3 metadata options cached by fingerprint.
    Falls back completely to local template suggestions if no LLM API key is set.
    """
    settings.transcripts_path.mkdir(parents=True, exist_ok=True)
    cache_file = settings.transcripts_path / f"{fingerprint}_metadata.json"

    if cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        return {
            "cached": True,
            "manual_fallback": cached.get("manual_fallback", False),
            "options": cached.get("options", []),
        }

    provider = (settings.LLM_PROVIDER or "none").lower()
    if provider == "none" or not settings.LLM_API_KEY:
        options = _manual_fallback_options(title, video_format, transcript_text, duration_sec)
        return {
            "cached": False,
            "manual_fallback": True,
            "message": "Chưa cấu hình LLM API key — đang dùng 3 phương án gợi ý mẫu (bạn có thể chỉnh sửa hoàn toàn thủ công).",
            "options": options,
        }

    options = await _call_llm_for_options(title, video_format, transcript_text, language, duration_sec)
    cache_file.write_text(
        json.dumps({"manual_fallback": False, "options": options}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {
        "cached": False,
        "manual_fallback": False,
        "options": options,
    }
