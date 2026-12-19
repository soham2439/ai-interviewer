"""Opt-in, in-memory signal analysis. Neither modality feeds the answer score."""

import io
import os
import threading
import wave
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import webrtcvad
from PIL import Image, UnidentifiedImageError

MIC_RATE = 16_000
VOICE_LOCK = threading.Lock()
VISION_LOCK = threading.Lock()


def speech_samples(blob: bytes):
    try:
        with wave.open(io.BytesIO(blob), "rb") as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, MIC_RATE):
                raise ValueError("Use 16 kHz mono 16-bit PCM WAV.")
            if not 0 < w.getnframes() <= MIC_RATE * 120:
                raise ValueError("Record up to two minutes.")
            pcm = w.readframes(w.getnframes())
            if len(pcm) != w.getnframes() * w.getsampwidth():
                raise ValueError("Incomplete WAV recording. Please record again.")
    except (wave.Error, EOFError) as exc:
        raise ValueError("Expected a WAV recording.") from exc
    frame = MIC_RATE * 2 * 30 // 1000  # WebRTC VAD accepts 10, 20 or 30 ms.
    vad = webrtcvad.Vad(2)
    speech = [
        i
        for i in range(0, len(pcm) - frame + 1, frame)
        if vad.is_speech(pcm[i : i + frame], MIC_RATE)
    ]
    if len(speech) < 8:
        raise ValueError("No clear speech detected. Move closer to the microphone and retry.")
    # Keep internal pauses for natural transcription and pad both ends by 300 ms.
    clipped = pcm[max(0, speech[0] - frame * 10) : speech[-1] + frame * 11]
    return np.frombuffer(clipped, dtype="<i2").astype("float32") / 32768, round(
        len(speech) * 0.03, 2
    )


@lru_cache(maxsize=1)
def whisper():
    from faster_whisper import WhisperModel

    cached = Path(".models/tiny.en")
    default = str(cached) if (cached / "model.bin").is_file() else "tiny.en"
    return WhisperModel(
        os.getenv("INTERVIEW_WHISPER", default), device="cpu", compute_type="int8", cpu_threads=2
    )


def transcribe(data):
    samples, voiced = speech_samples(data)
    with VOICE_LOCK:
        parts, _ = whisper().transcribe(samples, beam_size=3, condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in parts).strip()
    if not text:
        raise ValueError("No words recognized. Check your microphone and try again.")
    return {"text": text, "speech_seconds": voiced}


@lru_cache(maxsize=1)
def face_detector():
    return cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")


@lru_cache(maxsize=1)
def person_detector():
    from rfdetr import RFDETRNano

    kwargs = {"device": "cpu"}
    cached = Path(".models/rf-detr-nano.pth")
    if weights := os.getenv("INTERVIEW_RF_WEIGHTS") or (str(cached) if cached.is_file() else None):
        kwargs["pretrain_weights"] = weights
    return RFDETRNano(**kwargs)


def framing(boxes, width, height, brightness, detector):
    tips = []
    if brightness < 65:
        tips.append("Add soft light in front of you.")
    if brightness > 215:
        tips.append("Reduce glare or move away from direct light.")
    if len(boxes) == 0:
        tips.append("Move into the frame and face the camera.")
    elif len(boxes) > 1:
        tips.append("Several people are visible. Find a quiet spot alone.")
    else:
        x, y, w, h = boxes[0]
        if abs((x + w / 2) / width - 0.5) > 0.17:
            tips.append("Move toward the center of the frame.")
        lower, upper = (0.24, 0.68) if detector == "OpenCV" else (0.48, 1.0)
        if h / height < lower:
            tips.append("Move a little closer to the camera.")
        elif h / height > upper or y <= height * 0.015:
            tips.append("Step back to leave some headroom.")
    return {
        "detector": detector,
        "detections": len(boxes),
        "brightness": round(brightness),
        "tips": tips or ["Lighting and framing look good."],
    }


def frame_feedback(blob: bytes):
    try:
        with Image.open(io.BytesIO(blob), formats=["JPEG", "PNG"]) as im:
            if im.width > 1920 or im.height > 1080 or min(im.size) < 80:
                raise ValueError("Please send a camera frame up to 1920 x 1080.")
            rgb = np.array(im.convert("RGB"))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Expected a readable JPEG or PNG frame.") from exc
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    with VISION_LOCK:
        if os.getenv("INTERVIEW_CAMERA") == "rfdetr":
            detector = "RF-DETR"
            model = person_detector()
            predictions = model.predict(rgb, threshold=0.45)
            # COCO category IDs have gaps. RF-DETR maps them to names and
            # also handles the 0-based class IDs of fine-tuned checkpoints.
            boxes = [
                (x1, y1, x2 - x1, y2 - y1)
                for (x1, y1, x2, y2), label in zip(
                    predictions.xyxy, predictions.data["class_name"], strict=True
                )
                if label == "person"
            ]
        else:
            detector = "OpenCV"
            boxes = face_detector().detectMultiScale(
                cv2.equalizeHist(gray), scaleFactor=1.1, minNeighbors=5, minSize=(32, 32)
            )
    return framing(boxes, gray.shape[1], gray.shape[0], float(gray.mean()), detector)
