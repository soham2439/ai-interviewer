"""Local FAISS search over the practice guide, with optional MiniLM embeddings."""

import os
import re
from functools import lru_cache

import faiss
import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

from .catalog import CARDS, LEVELS


class Guide:
    def __init__(self, model: str | None = None):
        self.cards = list(CARDS.values())
        texts = [f"{c.tags} {c.topic} {c.question} {c.passage}" for c in self.cards]
        if model:
            from sentence_transformers import SentenceTransformer

            self.encoder = SentenceTransformer(model, device="cpu")
            self.vectorizer = None
        else:
            self.encoder = None
            self.vectorizer = TfidfVectorizer(
                analyzer="char_wb", ngram_range=(3, 5), dtype=np.float32
            ).fit(texts)
        embeddings = self.encode(texts)
        self.index = faiss.IndexFlatIP(embeddings.shape[1])
        self.index.add(embeddings)

    def encode(self, texts):
        if self.encoder:
            return self.encoder.encode(texts, normalize_embeddings=True).astype("float32")
        return self.vectorizer.transform(texts).toarray()

    def retrieve(self, role, category, skills, level, turns):
        seen = {CARDS[t["id"]].topic for t in turns}
        requested = {skill.casefold() for skill in skills}
        # Weak answers steer the next related search, without ever sending the
        # transcript to the question generator.
        focus = turns[-1]["missed"][:1] if turns else []
        query = " ".join([role, *skills, *focus])
        scores, indices = self.index.search(self.encode([query]), len(self.cards))
        candidates = []
        for score, index in zip(scores[0], indices[0]):
            c = self.cards[index]
            if c.topic in seen or c.category != category:
                continue
            distance = abs(LEVELS.index(c.difficulty) - LEVELS.index(level))
            matching_skill = any(
                re.search(rf"(?<!\w){re.escape(s)}(?!\w)", c.tags, re.IGNORECASE) for s in skills
            )
            # A direct topic match matters more than a related tag on another card.
            skill_score = 1.0 if c.topic.casefold() in requested else 0.5 * matching_skill
            relevance = float(score) + skill_score + (role in c.tags)
            # Prefer the requested level, then nearest available if exhausted.
            candidates.append((distance, -relevance, c.id))
        return [CARDS[id_] for _, _, id_ in sorted(candidates)[:3]]


@lru_cache(maxsize=1)
def guide():
    return Guide(os.getenv("INTERVIEW_EMBEDDER"))


# Small, readable synonym groups used by the offline scoring path.
GROUPS = {
    "training": "train trained",
    "unseen": "generalization generalize generalizes heldout test testing",
    "overfitting": "overfit memorizes memorization",
    "cross": "cv",
    "regularization": "regularize regularisation penalty penalties dropout",
    "cache": "cached caches caching",
    "slow": "slower slows latency",
    "search": "searched lookup scans scan",
    "storage": "disk space memory",
    "validation": "validate verifies validates checking checks",
    "writes": "updates inserts write",
    "result": "results achieved delivered increased improved reduced saved outcome decreased",
    "action": "actions implemented built fixed decided created proposed organized led changed developed",
    "situation": "project working worked deadline problem team client issue task",
    "goal": "goals needed tasked responsible responsibility objective target wanted",
    "communication": "communicate communicated discuss update tell share explain notify inform",
    "risk": "risks severity impact prioritize priority assess",
    "clarify": "ask understand constraints requirements scope",
    "check": "verify evaluate confirm review monitor measure",
}
SYNONYMS = {s: key for key, values in GROUPS.items() for s in values.split()}


def terms(text):
    words = re.findall(r"[\w+#]+", text.casefold())
    return {SYNONYMS.get(w, w) for w in words if w not in ENGLISH_STOP_WORDS and len(w) > 1}


def score_answer(answer, criteria):
    """Estimate coverage. Matching terminology does not establish factual correctness."""
    words = terms(answer)
    semantic = [0.0] * len(criteria)
    if guide().encoder and len(words) >= 3:
        parts = [s for s in re.split(r"[.!?\n]", answer) if len(terms(s)) >= 3][:32]
        encoded = guide().encode([*criteria, answer, *parts])
        semantic = (encoded[: len(criteria)] @ encoded[len(criteria) :].T).max(axis=1)

    hits, misses = [], []
    for concept, similarity in zip(criteria, semantic):
        keywords = terms(concept)
        overlap = len(keywords & words)
        # A shared noun like "cache" cannot by itself establish "populate
        # the cache on a miss". Single-keyword rubrics still use one hit.
        lexical = bool(keywords) and overlap >= min(2, len(keywords))
        found = len(words) >= 3 and (similarity >= 0.53 or lexical)
        (hits if found else misses).append(concept)
    return hits, misses
