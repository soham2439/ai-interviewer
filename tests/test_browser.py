"""Opt-in end-to-end QA against a real Uvicorn process and an isolated database."""

import base64
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_BROWSER") != "1", reason="Set RUN_BROWSER=1 for Chromium"
)

# Use synthetic MediaStreams to avoid hardware access and platform-dependent
# Chrome fake-device drivers. Everything after getUserMedia runs in the app.
MEDIA_INPUT = """
const testWav = "__WAV__";
navigator.mediaDevices.getUserMedia = async ({video, audio}) => {
  if (video) {
    const canvas = document.createElement("canvas");
    canvas.width = 320;
    canvas.height = 240;
    const ctx = canvas.getContext("2d");
    const stream = canvas.captureStream(5);
    const timer = setInterval(() => {
      if (!stream.active) return clearInterval(timer);
      ctx.fillStyle = "#101010";
      ctx.fillRect(0, 0, 320, 240);
      ctx.fillStyle = "#ffffff";
      ctx.fillRect((Date.now() / 10) % 300, 80, 12, 12);
    }, 150);
    return stream;
  }
  if (audio && testWav) {
    const context = new AudioContext({sampleRate: 16000});
    const destination = context.createMediaStreamDestination();
    const src = context.createBufferSource();
    const bytes = Uint8Array.from(atob(testWav), c => c.charCodeAt(0));
    src.buffer = await context.decodeAudioData(bytes.buffer);
    src.connect(destination);
    src.start(context.currentTime + 0.25);
    await context.resume();
    const timer = setInterval(() => {
      if (destination.stream.active) return;
      clearInterval(timer);
      context.close();
    }, 250);
    return destination.stream;
  }
  throw new Error("The test never opens a physical camera or microphone.");
};
"""


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("web")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp.as_posix()}/browser.db"}
    for key in ("QUESTION_MODEL_URL", "INTERVIEW_CAMERA", "INTERVIEW_EMBEDDER"):
        env.pop(key, None)
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "interviewer.api:app", "--port", port],
        env=env,
    )
    try:
        for _ in range(240):
            if server.poll() is not None:
                pytest.fail("Uvicorn failed to start")
            try:
                with urlopen(url + "/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(0.5)
        else:
            pytest.fail("Uvicorn did not become ready")
        yield url
    finally:
        server.terminate()
        server.wait(timeout=15)


@pytest.mark.parametrize("width", [375, 1366])
def test_browser(base_url, tmp_path, width):
    from playwright.sync_api import expect, sync_playwright

    wav = os.environ.get("TEST_SPEECH_WAV")
    data = base64.b64encode(Path(wav).read_bytes()).decode("ascii") if wav else ""
    with sync_playwright() as p:
        expect.set_options(timeout=15000)
        browser = p.chromium.launch(
            channel=os.getenv("CHROME_CHANNEL"), headless=True, timeout=120000
        )
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.add_init_script(script=MEDIA_INPUT.replace("__WAV__", data))
        page.set_default_timeout(90000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        def inspect(screen):
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            if os.getenv("CAPTURE_UI"):
                directory = Path("tmp/screens")
                directory.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=directory / f"{width}-{screen}.png", full_page=True)

        try:
            page.goto(base_url)
            page.evaluate("document.fonts.ready")
            inspect("setup")
            page.locator("#role").select_option("Backend")
            page.locator("#count").select_option("1")
            page.locator("#upload").set_input_files(
                {"name": "sample.txt", "mimeType": "text/plain", "buffer": b"Redis"}
            )
            expect(page.locator("#skills")).to_have_value("Redis")
            page.locator("#start").click()
            expect(page.locator("#question")).to_contain_text("Redis", timeout=20000)
            expect(page.locator("#cues li")).to_have_count(4)
            expect(page.locator("#cues")).to_be_visible()
            expect(page.locator("#cues")).to_contain_text("cache miss")
            expect(page.locator("#practice")).not_to_contain_text("Populate the cache")
            inspect("interview")
            page.locator("#camera").click()
            expect(page.locator("#tips")).to_contain_text("OpenCV", timeout=25000)
            expect(page.locator("#tips")).to_contain_text("soft light")
            # Explicit track.stop() never sends the hardware's "ended" event.
            # Exercise both the ended track and the browser disconnect event.
            page.locator("video").evaluate(
                """video => {
                  const track = video.srcObject.getVideoTracks()[0];
                  track.stop();
                  track.dispatchEvent(new Event('ended'));
                }"""
            )
            expect(page.locator("#tips")).to_contain_text("Camera disconnected")
            expect(page.locator("#camera")).to_have_text("Enable camera")
            expect(page.locator("video")).to_be_hidden()
            page.locator("#camera").click()
            expect(page.locator("#tips")).to_contain_text("OpenCV", timeout=25000)
            page.locator("#camera").click()
            if wav:
                page.locator("#record").click()
                expect(page.locator("#record")).to_have_text("Stop and transcribe")
                page.wait_for_timeout(7700)
                page.locator("#record").click()
                expect(page.locator("#audio")).to_contain_text("speech", timeout=60000)
                transcript = page.locator("#answer").input_value().casefold()
                assert len(transcript) > 20
                for word in os.getenv("TEST_SPEECH_WORDS", "").split():
                    assert word.casefold() in transcript
            page.locator("#answer").fill(
                "Read the cache before the database. Set a TTL and invalidate stale keys after writes."
            )
            page.locator("#submit").click()
            expect(page.locator("#feedback")).to_be_visible()
            inspect("feedback")
            page.locator("#continue").click()
            expect(page.locator("#report")).to_be_visible()
            inspect("report")
            with page.expect_download() as download:
                page.locator("#download").click()
            path = tmp_path / "practice.pdf"
            download.value.save_as(path)
            assert path.read_bytes().startswith(b"%PDF")

            # Keep CI independent of external employers while testing the report handoff.
            def openings(route):
                query = route.request.post_data_json
                assert query["role"] == "Backend" and query["skills"] == "Redis"
                route.fulfill(
                    json={
                        "total": 1,
                        "sources": [{"name": "fixture", "failed": False, "synced": time.time()}],
                        "jobs": [
                            {
                                "title": "Backend Engineer",
                                "location": "Pune",
                                "company": "Fixture",
                                "url": "https://example.org/jobs/1",
                                "matched_skills": ["Redis"],
                                "role_match": True,
                            }
                        ],
                    }
                )

            page.route("**/api/jobs", openings)
            page.locator("#report-jobs").click()
            expect(page.locator("#job-skills")).to_have_value("Redis")
            expect(page.locator(".vacancy a")).to_have_attribute(
                "href", "https://example.org/jobs/1"
            )
            expect(page.locator(".job-tags")).to_contain_text("Redis")
            inspect("jobs")
            page.reload()
            page.locator("#history").click()
            expect(page.locator(".session")).to_have_count(1)
            inspect("history")
            page.once("dialog", lambda dialog: dialog.accept())
            page.locator(".remove").click()
            expect(page.locator(".empty")).to_be_visible()
            assert not errors
        finally:
            browser.close()
