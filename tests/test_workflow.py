import pytest

from interviewer import workflow
from interviewer.catalog import CARDS, ROLES, skills_in
from interviewer.reading import READING
from interviewer.retrieval import guide, score_answer


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("QUESTION_MODEL_URL", raising=False)
    monkeypatch.delenv("INTERVIEW_EMBEDDER", raising=False)


def start(**kwargs):
    return workflow.advance(
        {
            "role": "Backend",
            "difficulty": "Medium",
            "category": "Technical",
            "count": 10,
            "resume": "Python, SQL, PostgreSQL",
            **kwargs,
        }
    )


def test_catalog_and_skill_boundaries():
    assert len(CARDS) == 109
    assert set(READING) == {c.topic for c in CARDS.values() if c.category == "Technical"}
    assert {"Resume", "Question", "Interview", "Evaluation", "Feedback", "Report"} == {
        n.split("_")[0].capitalize() for n in workflow.GRAPH.nodes if not n.startswith("__")
    }
    assert all(len(card.criteria) == 4 for card in CARDS.values())
    assert set(skills_in("C++ C# PostgreSQL, Python CNNs CI/CD RF DETR")) == {
        "C++",
        "C#",
        "PostgreSQL",
        "Python",
        "CNN",
        "CI/CD",
        "RF-DETR",
    }
    assert not skills_in("NoSQL notPython gitlab")


def test_faiss_uses_resume_and_guide_concepts():
    hits = guide().retrieve("Backend", "Technical", ["Redis"], "Easy", [])
    assert hits[0].topic == "Redis"
    terms = hits[0].criteria
    covered, missed = score_answer(hits[0].passage, terms)
    assert len(covered) == 4 and not missed
    assert score_answer("No idea", terms) == ([], list(terms))


@pytest.mark.parametrize("level", ["Easy", "Medium", "Hard"])
def test_exact_docker_skill_outranks_related_readiness_topic(level):
    session = start(role="DevOps", resume="Docker", difficulty=level)
    assert session["current"]["topic"] == "Docker"
    assert session["current"]["difficulty"] == level


def test_shared_topic_word_cannot_cover_a_missing_action():
    guide_points = CARDS["R03-M"].criteria
    covered, missed = score_answer(
        "Read the cache before the database. Set a TTL and invalidate stale keys after writes.",
        guide_points,
    )
    assert covered == [guide_points[0], guide_points[2]]
    assert missed == [guide_points[1], guide_points[3]]


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("category", ["Technical", "Behavioral", "Situational"])
def test_full_interview_no_repeats(role, category):
    state = start(role=role, category=category)
    assert "resume" not in state
    for i in range(10):
        card = CARDS[state["current"]["id"]]
        assert card.category == category
        state = workflow.advance({**state, "pending": card.passage if i % 2 else "I don't know."})
        assert len(state["turns"]) == i + 1
        assert "pending" not in state and "assessment" not in state
    assert state["current"] is None
    assert len({turn["topic"] for turn in state["turns"]}) == 10
    assert state["summary"]["total"] == 40
    assert state["summary"]["review"]


def test_adaptive_difficulty_and_summary():
    s = start(count=3)
    card = CARDS[s["current"]["id"]]
    s = workflow.advance({**s, "pending": card.passage})
    assert s["difficulty"] == "Hard"
    s = workflow.advance({**s, "pending": "Sorry"})
    assert s["difficulty"] == "Medium"
    s = workflow.advance({**s, "pending": "Sorry"})
    assert s["summary"]["average"] == 33
    assert s["summary"]["covered"] == 4
    with pytest.raises(ValueError, match="complete"):
        workflow.advance({**s, "pending": "another answer"})


def test_local_generation_is_grounded_and_receives_no_private_input(monkeypatch):
    calls = []

    def generate(**context):
        calls.append(context)
        return f"How would you test {context['topic']} at scale?"

    monkeypatch.setattr(workflow, "generate_question", generate)
    s = start(resume="private-address@example.test Redis")
    assert s["current"]["source"] == "QLoRA"
    s = workflow.advance({**s, "pending": "confidential transcript"})
    assert calls[1]["history"] == [s["turns"][0]["question"]]
    assert "private-address" not in str(calls) and "confidential" not in str(calls)
    monkeypatch.setattr(workflow, "generate_question", lambda **_: "<script>alert(1)</script>?")
    assert start()["current"]["source"] == "Guide"
    assert start(category="Behavioral")["current"]["source"] == "Guide"


def test_remote_tracing_stays_disabled_in_an_instrumented_shell(monkeypatch):
    from langsmith import get_tracing_context, tracing_context

    def inspect(state):
        assert get_tracing_context()["enabled"] is False
        return state

    monkeypatch.setattr(workflow.GRAPH, "invoke", inspect)
    with tracing_context(enabled=True):
        assert "resume" not in start()
        assert get_tracing_context()["enabled"] is True


def test_unseen_protocol_and_generic_hard_prompt_use_the_guide():
    reference = "TCP uses sequence numbers and acknowledgments."
    assert not workflow.fits_card(
        "How does a TCP acknowledgment differ from a UDP ACK?", "TCP", "Hard", reference, []
    )
    simple = "How does TCP keep data in order?"
    assert workflow.fits_card(simple, "TCP", "Easy", reference, [])
    assert not workflow.fits_card(simple, "TCP", "Hard", reference, [])
    assert workflow.fits_card(
        "How would you diagnose TCP performance under packet loss?", "TCP", "Hard", reference, []
    )
