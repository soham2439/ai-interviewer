"""Optional local QLoRA question generation. The app remains usable without the server."""

import json
import logging
import os
import re
from difflib import SequenceMatcher
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

LOG = logging.getLogger(__name__)
SYSTEM = (
    "Write one technical interview question at the requested difficulty, grounded in "
    "the reference. Avoid earlier questions. Output the question only, without an answer."
)
MODEL_NAME = "interview-questions"


def prompt(topic: str, difficulty: str, reference: str, history: list[str]) -> list[dict]:
    previous = " | ".join(text[:300] for text in history[-3:]) or "None"
    return [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": (
                f"Topic: {topic[:100]}\nDifficulty: {difficulty[:20]}\n"
                f"Reference: {reference[:1200]}\nEarlier questions: {previous}"
            ),
        },
    ]


def valid_question(text: str, topic: str, reference: str, history: list[str]) -> bool:
    if not (16 <= len(text) <= 360 and text.endswith("?") and text.count("?") == 1):
        return False
    if re.search(
        r"[\r\n<>]|https?://|\b(answer|question|solution|reference)\s*:", text, re.IGNORECASE
    ):
        return False
    normalized = " ".join(text.lower().split())
    if any(
        SequenceMatcher(None, normalized, " ".join(q.lower().split())).ratio() > 0.88
        for q in history
    ):
        return False
    words = set(re.findall(r"[a-z0-9+#-]+", normalized))
    anchors = set(re.findall(r"[a-z0-9+#-]+", topic.lower()))
    anchors |= {w for w in re.findall(r"[a-z0-9+#-]+", reference.lower()) if len(w) >= 6}
    return bool(
        words.intersection(anchors - {"about", "using", "which", "would", "should", "between"})
    )


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fits_card(text: str, topic: str, difficulty: str, reference: str, history: list[str]) -> bool:
    """Conservatively reject unsupported comparisons and generic prompts at high levels."""
    if not valid_question(text, topic, reference, history) or len(text) > 300:
        return False
    topic_words = set(re.findall(r"[a-z0-9+#]+", topic.lower())) - {"and", "or", "of", "in", "for"}
    if not topic_words.intersection(re.findall(r"[a-z0-9+#]+", text.lower())):
        return False
    # For example, a TCP reference alone cannot establish claims about UDP.
    context = f"{topic} {reference}".casefold()
    for term in re.findall(r"\b[A-Z][A-Z0-9]{1,}\b", text):
        if not re.search(rf"\b{re.escape(term.casefold())}\b", context):
            return False
    if difficulty == "Hard":
        applied = (
            r"\b(would|design|debug|diagnose|trade-?offs?|when|if|under|failure|scale|without)\b"
        )
        return bool(re.search(applied, text, re.IGNORECASE))
    return True


def generate_question(
    *, topic: str, difficulty: str, reference: str, history: list[str]
) -> str | None:
    """Return None for disabled service, unreachable endpoint or rejected generation."""
    endpoint = os.getenv("QUESTION_MODEL_URL", "").strip().rstrip("/")
    if not endpoint:
        return None
    try:
        url = urlsplit(endpoint)
        if (
            url.scheme not in {"http", "https"}
            or url.hostname not in {"localhost", "127.0.0.1", "::1"}
            or url.username is not None
            or url.query
            or url.fragment
        ):
            raise ValueError("QUESTION_MODEL_URL must target a loopback chat service")
        payload = {
            "model": os.getenv("QUESTION_MODEL", MODEL_NAME),
            "messages": prompt(topic, difficulty, reference, history),
            "temperature": 0,
            "max_tokens": 100,
        }
        request = Request(
            endpoint + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        client = build_opener(ProxyHandler({}), _NoRedirects())
        with client.open(request, timeout=30) as response:
            candidate = json.load(response)["choices"][0]["message"]["content"]
        if isinstance(candidate, str) and valid_question(
            candidate.strip(), topic, reference, history
        ):
            return candidate.strip()
        LOG.warning("Local question rejected by format, topic or repetition check")
    except (OSError, URLError, ValueError, TypeError, KeyError, IndexError) as error:
        LOG.warning("Local question model unavailable (%s)", type(error).__name__)
    return None
