import io
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

from interviewer.api import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("QUESTION_MODEL_URL", raising=False)
    monkeypatch.delenv("INTERVIEW_CAMERA", raising=False)
    monkeypatch.delenv("INTERVIEW_EMBEDDER", raising=False)
    with TestClient(create_app("sqlite:///" + (tmp_path / "test.db").as_posix())) as client:
        yield client


def test_private_session_lifecycle(client):
    response = client.post(
        "/api/sessions",
        json={"role": "Backend", "resume": "secret-name@example.test Redis", "count": 1},
    )
    assert response.status_code == 201
    assert "secret-name" not in response.text
    assert response.json()["skills"] == ["Redis"]
    url = "/api/sessions/" + response.json()["id"]
    assert client.get(url + "/report.pdf").status_code == 409
    answer = {"answer": "Caching <danger> & invalidation. " * 100, "revision": 0}
    result = client.post(url + "/answer", json=answer)
    assert result.status_code == 200 and result.json()["summary"]
    assert client.post(url + "/answer", json=answer).status_code == 409
    pdf = client.get(url + "/report.pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    pages = PdfReader(io.BytesIO(pdf.content)).pages
    text = "".join(p.extract_text() for p in pages)
    assert "Redis" in text and "Caching <danger> & invalidation" in text
    assert len(pages) >= 2
    assert "no-store" in pdf.headers["cache-control"]
    token = client.cookies.get("cadence_owner")
    client.cookies.clear()
    assert client.get("/api/sessions").json() == []
    assert client.get(url).status_code == 404
    assert client.get(url + "/report.pdf").status_code == 404
    assert client.post(url + "/answer", json=answer).status_code == 404
    assert client.delete(url).status_code == 404
    client.cookies.clear()
    client.cookies.set("cadence_owner", token)
    assert len(client.get("/api/sessions").json()) == 1
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_duplicate_submits_commit_once(client):
    item = client.post("/api/sessions", json={"count": 2}).json()
    url = "/api/sessions/" + item["id"]
    with ThreadPoolExecutor(2) as pool:
        codes = pool.map(
            lambda _: (
                client.post(
                    url + "/answer", json={"revision": 0, "answer": "multithreading"}
                ).status_code
            ),
            range(2),
        )
    assert sorted(codes) == [200, 409]
    assert len(client.get(url).json()["turns"]) == 1


def test_api_validation(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/").status_code == 200
    assert (
        client.post("/api/sessions", headers={"Sec-Fetch-Site": "cross-site"}, json={}).status_code
        == 403
    )
    for setup in (
        {"count": 11},
        {"category": "Invalid"},
        {"difficulty": "unspecified"},
        {"role": "N/A"},
        {"resume": "z" * 25000},
        {"owner": "someone"},
    ):
        assert client.post("/api/sessions", json=setup).status_code == 422
    for path in ("resume", "transcribe", "frame"):
        assert client.post("/api/" + path, files={"file": ("bad", b"\x00\xff")}).status_code == 422
    assert client.post("/api/resume", files={"file": ("large", b"a" * 2000001)}).status_code == 413
    assert client.post("/api/frame", files={"file": ("large", b"a" * 4100001)}).status_code == 413
    state = client.post("/api/sessions", json={}).json()
    url = "/api/sessions/" + state["id"] + "/answer"
    for message in ("", "    ", "x" * 4001):
        assert client.post(url, json={"answer": message, "revision": 0}).status_code == 422


def test_pdf_resume_parsing(client):
    data = io.BytesIO()
    pdf = Canvas(data)
    pdf.drawString(50, 650, "Python OpenCV and PostgreSQL")
    pdf.save()
    response = client.post("/api/resume", files={"file": ("resume.pdf", data.getvalue())})
    assert sorted(response.json()["skills"]) == ["OpenCV", "PostgreSQL", "Python"]
    text = client.post("/api/resume", files={"file": ("resume.txt", b"FastAPI and Python")})
    assert set(text.json()["skills"]) == {"Python", "FastAPI"}


def test_validation_never_echoes_private_input(client):
    marker = "private-address@example.test"
    response = client.post("/api/sessions", json={"resume": marker * 1000})
    assert response.status_code == 422
    assert marker not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=strict" in response.headers["set-cookie"]
