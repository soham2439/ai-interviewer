"""Public vacancies only. Profiles stay in memory during ranking."""

import asyncio
import html
import json
import logging
import os
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .catalog import SKILLS

LOG = logging.getLogger(__name__)
MAX_AGE = 48 * 3600
MAX_BYTES = 32 * 1024 * 1024
ROLE_TERMS = {
    "Machine learning": (
        "machine learning",
        "ml",
        "ai",
        "artificial intelligence",
        "data scientist",
        "nlp",
        "deep learning",
        "llm",
        "applied scientist",
    ),
    "Backend": (
        "backend",
        "back end",
        "back-end",
        "api engineer",
        "server side",
        "server-side",
        "full stack",
        "full-stack",
        "distributed systems",
        "platform engineer",
    ),
    "Computer vision": (
        "computer vision",
        "perception",
        "image processing",
        "video analytics",
        "visual computing",
        "robotics",
    ),
    "DevOps": (
        "devops",
        "sre",
        "site reliability",
        "cloud engineer",
        "infrastructure",
        "platform engineer",
        "production engineer",
    ),
    "Software engineering": (
        "software",
        "sde",
        "swe",
        "backend",
        "frontend",
        "full stack",
        "full-stack",
        "developer",
        "software development",
    ),
}
TECH = re.compile(
    r"\b(engineer(s|ing)?|developer|scientist|programmer|architect|sde|swe|sre|mlops)\b",
    re.IGNORECASE,
)
INTERN = re.compile(r"\b(interns?|internships?|co[- ]?op)\b", re.IGNORECASE)
TERMS = list(dict.fromkeys(s for group in SKILLS.values() for s in group))
TOKENS = {s: "skill" + s.encode().hex() for s in TERMS}
SKILL_RE = re.compile(
    r"(?<!\w)(?:"
    + "|".join(rf"(?P<s{i}>{re.escape(s)})" for i, s in enumerate(TERMS))
    + r")s?(?!\w)",
    re.IGNORECASE,
)
ROLE_RE = {
    k: re.compile(r"\b(?:" + "|".join(map(re.escape, v)) + r")\b", re.IGNORECASE)
    for k, v in ROLE_TERMS.items()
}
ROLE_CODE = {name: "role" + name.encode().hex() for name in ROLE_TERMS}
SCHEMA = """
CREATE TABLE IF NOT EXISTS boards (
    source TEXT PRIMARY KEY, synced REAL NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS listings (
    source TEXT, external_id INTEGER, company TEXT, title TEXT, location TEXT,
    url TEXT, updated TEXT, expires REAL, intern INTEGER, skills TEXT,
    roles TEXT, UNIQUE(source, external_id)
);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(roles, skills);
CREATE TRIGGER IF NOT EXISTS added AFTER INSERT ON listings BEGIN
  INSERT INTO search(rowid,roles,skills)
  VALUES(new.rowid,new.roles,new.skills);
END;
CREATE TRIGGER IF NOT EXISTS removed AFTER DELETE ON listings BEGIN
  DELETE FROM search WHERE rowid=old.rowid;
END;
"""


def fetch(board):
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    with urlopen(Request(url, headers={"User-Agent": "Cadence/1.0"}), timeout=15) as response:
        if response.status != 200:
            raise ValueError("Expected a complete snapshot")
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Snapshot exceeds limit")
    return json.loads(data)


def normalise(board, data):
    rows = {}
    jobs = data["jobs"]
    if not isinstance(jobs, list) or data["meta"]["total"] != len(jobs):
        raise ValueError("Incomplete snapshot")
    for job in jobs:
        key = job["id"]
        url = job["absolute_url"]
        target = urlsplit(url)
        if (
            not isinstance(key, int)
            or key in rows
            or target.scheme != "https"
            or not target.hostname
            or target.username is not None
            or "\\" in url
        ):
            raise ValueError("Invalid listing")
        title = job["title"].strip()
        if not title:
            raise ValueError("Missing title")
        place = (job.get("location") or {}).get("name") or "Unspecified"
        body = html.unescape(job.get("content") or "")
        body = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", body)).split())[:20000]
        matched = {TERMS[int(m.lastgroup[1:])] for m in SKILL_RE.finditer(title + " " + body)}
        skills = " ".join(TOKENS[s] for s in TERMS if s in matched)
        roles = " ".join(
            ROLE_CODE[r]
            for r, pattern in ROLE_RE.items()
            if TECH.search(title)
            and (
                pattern.search(title)
                or (
                    r == "Backend"
                    and re.search(r"\bsoftware engineer\b", title, re.IGNORECASE)
                    and pattern.search(body)
                )
            )
        )
        deadline = job.get("application_deadline")
        expires = datetime.fromisoformat(deadline).timestamp() if deadline else None
        rows[key] = (
            job.get("company_name") or board,
            title,
            place,
            url,
            job.get("updated_at"),
            expires,
            int(bool(INTERN.search(title))),
            skills,
            roles,
        )
    return rows


class JobIndex:
    def __init__(self, path, boards, interval=3600):
        self.path = Path(path)
        self.boards = tuple(dict.fromkeys(boards))
        if any(not re.fullmatch("[a-zA-Z0-9_-]{1,100}", b) for b in self.boards):
            raise ValueError("Use Greenhouse board tokens, not URLs")
        self.interval = interval
        self.requested = asyncio.Event()
        self.ready = asyncio.Event()
        self.busy = False

    @classmethod
    def configured(cls):
        boards = os.getenv("CADENCE_JOB_BOARDS", "stripe,groww").split(",")
        return cls(
            os.getenv("CADENCE_JOB_DB", "jobs.sqlite3"),
            [x.strip() for x in boards if x.strip()],
            max(300, int(os.getenv("CADENCE_JOB_INTERVAL", "3600"))),
        )

    def initialize(self):
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    def apply(self, board, payload, timestamp):
        incoming = normalise(board, payload)
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prev = db.execute("SELECT synced FROM boards WHERE source=?", (board,)).fetchone()
            if prev and prev[0] >= timestamp:
                return
            existing = {
                row[1]: row[2:]
                for row in db.execute("SELECT * FROM listings WHERE source=?", (board,))
            }
            # DELETE + INSERT triggers keep FTS rowids consistent in the same transaction.
            changed = {
                k for k in existing.keys() | incoming.keys() if existing.get(k) != incoming.get(k)
            }
            db.executemany(
                "DELETE FROM listings WHERE source=? AND external_id=?",
                ((board, k) for k in changed if k in existing),
            )
            db.executemany(
                "INSERT INTO listings VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                ((board, k, *incoming[k]) for k in sorted(changed) if k in incoming),
            )
            db.execute("INSERT OR REPLACE INTO boards VALUES(?,?,0)", (board, timestamp))

    def sync(self, getter=None):
        getter = getter or fetch
        for board in self.boards:
            start = time.time()
            try:
                self.apply(board, getter(board), start)
            except (
                OSError,
                HTTPException,
                sqlite3.Error,
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                OverflowError,
            ) as exc:
                LOG.warning("Could not update board %s (%s)", board, type(exc).__name__)
                with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
                    db.execute(
                        """INSERT INTO boards VALUES(?,0,1)
                        ON CONFLICT(source) DO UPDATE SET failed=1 WHERE synced < ?""",
                        (board, start),
                    )

    async def run(self):
        # Keep the interview workflow offline until Jobs is opened.
        await self.requested.wait()
        while True:
            self.busy = True
            try:
                await asyncio.to_thread(self.initialize)
                await asyncio.to_thread(self.sync)
            except Exception:
                LOG.exception("Job index unavailable")
            finally:
                self.busy = False
                self.ready.set()
            await asyncio.sleep(self.interval)

    def recommend(self, role, skills, location="", internships=False, limit=12, now=None):
        now = time.time() if now is None else now
        requested = {s for s in skills if s in TOKENS}
        query = " OR ".join([ROLE_CODE[role], *(TOKENS[s] for s in sorted(requested))])
        marks = ",".join("?" for _ in self.boards)
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            states = {s["source"]: s for s in db.execute("SELECT * FROM boards")}
            available = f"""JOIN boards b ON b.source=j.source
                WHERE j.source IN ({marks}) AND b.synced>=? AND (j.expires IS NULL OR j.expires>?)"""
            params = (*self.boards, now - MAX_AGE, now)
            total = db.execute("SELECT count(*) FROM listings j " + available, params).fetchone()[0]
            city = location.lower().replace("bangalore", "bengaluru").replace("gurgaon", "gurugram")
            matches = db.execute(
                f"""SELECT j.title,j.company,j.location,j.url,j.updated,
                j.skills,j.roles,bm25(search,6,2) AS relevance FROM listings j
                JOIN search ON search.rowid=j.rowid {available}
                AND search MATCH ?
                AND instr(replace(replace(lower(j.location),'bangalore','bengaluru'),
                    'gurgaon','gurugram'),?)>0 AND j.intern>=?
                ORDER BY relevance, j.external_id LIMIT 600""",
                (*params, query, city.strip(), int(internships)),
            ).fetchall()
        ranked = []
        for row in matches:
            if not TECH.search(row["title"]):
                continue
            direct = ROLE_CODE[role] in row["roles"].split()
            common = sorted(s for s in requested if TOKENS[s] in row["skills"].split())
            if not direct and not common:
                continue
            # Prioritise the selected field, then prefer more overlapping skills.
            weight = 7 * int(direct) + min(len(common), 6)
            ranked.append(
                (
                    weight,
                    {
                        **{k: row[k] for k in ("title", "company", "location", "url", "updated")},
                        "role_match": direct,
                        "matched_skills": common,
                    },
                )
            )
        ranked.sort(key=lambda p: -p[0])  # stable BM25 tie breaking
        items = {}
        for _, item in ranked:
            items.setdefault(item["url"], item)
        return {
            "jobs": list(items.values())[:limit],
            "total": total,
            "sources": [
                {
                    "name": b,
                    "synced": states[b]["synced"] if b in states else 0,
                    "failed": b not in states or bool(states[b]["failed"]),
                }
                for b in self.boards
            ],
        }
