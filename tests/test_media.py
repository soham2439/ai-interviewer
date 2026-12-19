import io
import wave

import cv2
import numpy as np
import pytest

from interviewer import media


def test_vad_rejects_silence():
    data = io.BytesIO()
    with wave.open(data, "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", ""))
        f.writeframes(bytes(32000))
    with pytest.raises(ValueError, match="No clear speech"):
        media.transcribe(data.getvalue())


def test_framing():
    tips = media.framing([(0, 2, 10, 12)], 100, 100, 22, "OpenCV")["tips"]
    assert len(tips) == 3
    tips = media.framing([(30, 15, 40, 40)], 100, 100, 145, "OpenCV")["tips"]
    assert tips == ["Lighting and framing look good."]
    assert "Several" in media.framing([1, 2], 120, 100, 100, "RF-DETR")["tips"][0]


@pytest.mark.parametrize("class_ids", [(1, 90), (0, 1)])
def test_blank_frame_and_rfdetr_labels(monkeypatch, class_ids):
    monkeypatch.delenv("INTERVIEW_CAMERA", raising=False)
    image = cv2.imencode(".jpg", np.zeros((192, 320, 3), np.uint8))[1].tobytes()
    result = media.frame_feedback(image)
    assert result["brightness"] == result["detections"] == 0
    assert result["detector"] == "OpenCV"

    class Fake:
        class_names = ("person", "toothbrush")
        xyxy = ((100, 20, 210, 180), (10, 30, 200, 160))

        def __init__(self):
            self.class_id = class_ids
            self.data = {"class_name": np.array(["person", "toothbrush"])}

        def predict(self, rgb, threshold):
            return self

    monkeypatch.setenv("INTERVIEW_CAMERA", "rfdetr")
    monkeypatch.setattr(media, "person_detector", Fake)
    result = media.frame_feedback(image)
    assert result["detections"] == 1 and result["detector"] == "RF-DETR"


def test_truncated_wav_rejected():
    data = io.BytesIO()
    with wave.open(data, "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", ""))
        f.writeframes(bytes(32000))
    with pytest.raises(ValueError, match="Incomplete WAV"):
        media.speech_samples(data.getvalue()[:-100])
