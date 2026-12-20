"""No external network calls in tests."""

import asyncio
import time
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from interviewer import jobs
from interviewer.api import create_app


def opening(key, title="Backend Engineer", skills="Python, SQL", place="Pune", **kwargs):
    return dict(
        id=key,
        title=title,
        content=f"&lt;p&gt;{skills}&lt;/p&gt;",
        location={"name": place},
        absolute_url=f"https://example.org/{key}",
        **kwargs,
    )


def snapshot(*rows):
    return {"jobs": list(rows), "meta": {"total": len(rows)}}


@pytest.fixture
def index(tmp_path):
    idx = jobs.JobIndex(tmp_path / "index.sqlite3", ["test"])
    idx.initialize()
    return idx


def test_refresh_add_edit_close_reopen_and_old_response(index):
    now = time.time()
    index.apply("test", snapshot(opening(1), opening(2)), now)
    batch = snapshot(opening(2, "Computer Vision Engineer", "OpenCV"), opening(3))
    index.apply("test", batch, now + 1)
    index.apply("test", batch, now + 2)
    index.apply("test", snapshot(), now - 1)
    result = index.recommend("Backend", ["Python"])
    assert result["total"] == 2
    assert [job["url"] for job in result["jobs"]] == ["https://example.org/3"]
    assert index.recommend("Computer vision", [])["jobs"][0]["title"] == "Computer Vision Engineer"
    index.apply("test", snapshot(), now + 3)
    assert index.recommend("Backend", [])["total"] == 0
    index.apply("test", snapshot(opening(3)), now + 4)
    assert len(index.recommend("Backend", [])["jobs"]) == 1


def test_matching_location_and_title_filters(index):
    index.apply(
        "test",
        snapshot(
            opening(1, "Backend Engineer, Internal Tools", "C#"),
            opening(2, "Software Engineer, Intern", "Backend C++", "Bangalore"),
            opening(3, "Backend Developer", "SQL C++", "Bengaluru"),
            opening(4, "Backend Developer", "Python FastAPI", "Bengaluru"),
            opening(5, "HR Intern", "Python"),
        ),
        time.time(),
    )
    assert index.recommend("Backend", ["Python", "FastAPI"])["jobs"][0]["url"].endswith("/4")
    assert index.recommend("Backend", ["SQL", "C++"])["jobs"][0]["url"].endswith("/3")
    items = index.recommend("Backend", ["C++", "C#"], "Bengaluru", True)["jobs"]
    assert len(items) == 1 and items[0]["matched_skills"] == ["C++"]
    assert not index.recommend("Computer vision", [], "Pune")["jobs"]
    assert not index.recommend("Backend", [], "Pune", True)["jobs"]


@pytest.mark.parametrize(
    "bad",
    [
        {"meta": {"total": 2}, "jobs": []},
        snapshot(opening(1), opening(1)),
        {},
        snapshot({**opening(1), "absolute_url": "javascript:alert(1)"}),
    ],
)
def test_incomplete_feed_keeps_cache_with_expiry(index, bad):
    now = time.time()
    index.apply("test", snapshot(opening(1)), now)
    index.sync(lambda _: bad)
    result = index.recommend("Backend", [])
    assert result["total"] == 1 and result["sources"][0]["failed"]
    assert index.recommend("Backend", [], now=now + jobs.MAX_AGE + 1)["total"] == 0


def test_affected_board_only_and_deadline(tmp_path):
    index = jobs.JobIndex(tmp_path / "jobs.db", ["first", "second"])
    index.initialize()
    index.apply("first", snapshot(opening(1)), time.time())

    def provider(name):
        if name == "first":
            raise TimeoutError()
        return snapshot(opening(2, application_deadline=datetime.now(UTC).isoformat()), opening(3))

    index.sync(provider)
    result = index.recommend("Backend", [])
    assert result["total"] == 2
    assert [s["failed"] for s in result["sources"]] == [True, False]


def test_background_reindex(tmp_path, monkeypatch):
    values = iter([snapshot(opening(1)), snapshot(opening(2))])
    monkeypatch.setattr(jobs, "fetch", lambda _: next(values, snapshot(opening(2))))

    async def run():
        idx = jobs.JobIndex(tmp_path / "jobs.db", ["test"], interval=0.02)
        task = asyncio.create_task(idx.run())
        try:
            idx.requested.set()
            await asyncio.wait_for(idx.ready.wait(), timeout=3)
            for _ in range(100):
                if idx.recommend("Backend", [])["jobs"][0]["url"].endswith("/2"):
                    return
                await asyncio.sleep(0.01)
            pytest.fail("Scheduled update missing")
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_jobs_endpoint_is_local_and_read_only(tmp_path, monkeypatch):
    calls = []

    def provider(board):
        calls.append(board)
        return snapshot(opening(42))

    monkeypatch.setattr(jobs, "fetch", provider)
    monkeypatch.setenv("CADENCE_JOB_DB", str(tmp_path / "jobs.db"))
    monkeypatch.setenv("CADENCE_JOB_BOARDS", "test")
    with TestClient(create_app("sqlite:///" + (tmp_path / "app.db").as_posix())) as c:
        assert c.get("/health").status_code == 200 and not calls
        payload = {"role": "Backend", "skills": "Python private-note"}
        assert (
            c.post("/api/jobs", json=payload, headers={"sec-fetch-site": "cross-site"}).status_code
            == 403
        )
        assert c.post("/api/jobs", json={**payload, "url": "bad"}).status_code == 422
        for _ in range(80):
            resp = c.post("/api/jobs", json=payload)
            if resp.status_code != 202:
                break
            time.sleep(0.02)
        assert resp.status_code == 200
        assert "private-note" not in resp.text
        assert resp.json()["jobs"][0]["matched_skills"] == ["Python"]
        assert c.get("/api/sessions").json() == [] and calls == ["test"]
