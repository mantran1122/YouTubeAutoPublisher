import pytest
from pathlib import Path

from app.services.ai.asr_service import segments_to_srt, segments_to_vtt, transcribe_video
from app.services.ai.metadata_service import filter_chapters_by_duration, generate_metadata_options
from app.services.drive.drive_service import extract_drive_file_id


def test_srt_and_vtt_formatting():
    segments = [
        {"start": 0.5, "end": 3.25, "text": "Xin chào mọi người"},
        {"start": 601.0, "end": 605.5, "text": "Phần thứ hai"},
    ]
    srt = segments_to_srt(segments)
    assert "00:00:00,500 --> 00:00:03,250" in srt
    assert "00:10:01,000 --> 00:10:05,500" in srt

    vtt = segments_to_vtt(segments)
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.500 --> 00:00:03.250" in vtt


def test_filter_chapters_by_duration():
    chapters = [
        {"timestamp": "00:00", "label": "Intro"},
        {"timestamp": "01:30", "label": "Main"},
        {"timestamp": "05:00", "label": "Too late"},
    ]
    filtered = filter_chapters_by_duration(chapters, duration_sec=120.0)
    assert len(filtered) == 2
    assert [c["label"] for c in filtered] == ["Intro", "Main"]


@pytest.mark.asyncio
async def test_metadata_manual_fallback_and_asr_fallback():
    meta = await generate_metadata_options(
        title="Video Test Phase 3",
        fingerprint="fp_phase3_fallback_test",
        video_format="SHORT",
        duration_sec=45.0,
    )
    assert meta["manual_fallback"] is True
    assert len(meta["options"]) == 3
    assert "#Shorts" in meta["options"][0]["description"]

    asr = await transcribe_video(
        video_path=Path("dummy.mp4"),
        fingerprint="fp_phase3_asr_fallback",
        language="vi",
    )
    assert asr["manual_fallback"] is True


def test_extract_drive_file_id():
    assert extract_drive_file_id("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz/view?usp=sharing") == "1AbCdEfGhIjKlMnOpQrStUvWxYz"
    assert extract_drive_file_id("https://drive.google.com/open?id=1AbCdEfGhIjKlMnOpQrStUvWxYz") == "1AbCdEfGhIjKlMnOpQrStUvWxYz"
    assert extract_drive_file_id("1AbCdEfGhIjKlMnOpQrStUvWxYz") == "1AbCdEfGhIjKlMnOpQrStUvWxYz"
    with pytest.raises(ValueError):
        extract_drive_file_id("https://example.com/not-a-drive-file")
