"""Opt-in checks for real local models. Run each test separately on low-memory PCs."""

import os
from pathlib import Path

import pytest

from interviewer import media


@pytest.mark.skipif(not os.getenv("TEST_SPEECH_WAV"), reason="Set TEST_SPEECH_WAV")
def test_local_speech():
    audio = Path(os.environ["TEST_SPEECH_WAV"]).read_bytes()
    result = media.transcribe(audio)
    assert result["speech_seconds"] > 0.2
    assert len(result["text"].split()) >= 3
    if expected := os.getenv("TEST_SPEECH_WORDS"):
        assert all(word.casefold() in result["text"].casefold() for word in expected.split())


@pytest.mark.skipif(os.getenv("RUN_RFDETR") != "1", reason="Set RUN_RFDETR=1")
def test_local_person_detection(monkeypatch):
    from matplotlib import get_data_path

    # Matplotlib, installed by RF-DETR, includes a public-domain portrait.
    portrait = Path(get_data_path()) / "sample_data" / "grace_hopper.jpg"
    checkpoint = Path(os.getenv("INTERVIEW_RF_WEIGHTS", ".models/rf-detr-nano.pth"))
    assert checkpoint.is_file(), "Set INTERVIEW_RF_WEIGHTS to an existing RF-DETR Nano checkpoint"
    monkeypatch.setenv("INTERVIEW_RF_WEIGHTS", str(checkpoint.resolve()))
    monkeypatch.setenv("INTERVIEW_CAMERA", "rfdetr")
    result = media.frame_feedback(portrait.read_bytes())
    assert result["detector"] == "RF-DETR"
    assert result["detections"] == 1
    assert result["tips"] and result["brightness"] > 0
