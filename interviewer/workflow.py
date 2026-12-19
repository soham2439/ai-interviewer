"""A graph run handles exactly one user interaction. Only public state persists."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from question_model import fits_card, generate_question

from .catalog import CARDS, LEVELS, skills_in
from .reading import READING
from .retrieval import guide, score_answer


class State(TypedDict, total=False):
    role: str
    category: str
    difficulty: str
    count: int
    resume: str
    skills: list[str]
    turns: list[dict]
    current: dict | None
    pending: str
    assessment: dict
    summary: dict


def resume_agent(s):
    return {"skills": skills_in(s["resume"]), "turns": []}


def question_agent(s):
    ranked = guide().retrieve(s["role"], s["category"], s["skills"], s["difficulty"], s["turns"])
    card = ranked[0]
    prompt = card.question
    source = "Guide"
    if card.category == "Technical":
        history = [t["question"] for t in s["turns"]]
        candidate = generate_question(
            topic=card.topic,
            difficulty=card.difficulty,
            reference=card.passage,
            history=history[-4:],
        )
        # Model output is untrusted. Require one short, grounded question.
        if candidate and fits_card(candidate, card.topic, card.difficulty, card.passage, history):
            prompt, source = candidate, "QLoRA"
    return {
        "current": {
            "id": card.id,
            "question": prompt,
            "topic": card.topic,
            "difficulty": card.difficulty,
            "source": source,
        },
        "difficulty": card.difficulty,
    }


def interview_agent(s):
    if len(s["turns"]) >= s["count"]:
        raise ValueError("This interview is complete.")
    if not s.get("current") or not s["pending"].strip():
        raise ValueError("An answer and active question are required.")
    if any(t["id"] == s["current"]["id"] for t in s["turns"]):
        raise ValueError("The current question has already been answered.")
    return {"pending": s["pending"].strip()}


def evaluation_agent(s):
    card = CARDS[s["current"]["id"]]
    hits, missed = score_answer(s["pending"], card.criteria)
    return {
        "assessment": {
            "score": round(100 * len(hits) / len(card.criteria)),
            "covered": hits,
            "missed": missed,
            "reference": card.passage,
            "reading": READING.get(card.topic),
        }
    }


def feedback_agent(s):
    review = s["assessment"]
    score = review["score"]
    before = LEVELS.index(s["difficulty"])
    shift = 1 if score >= 75 else -1 if score <= 25 else 0
    next_level = LEVELS[max(0, min(len(LEVELS) - 1, before + shift))]
    tip = (
        "Practice explaining this point in your own words. " + review["missed"][0] + "."
        if review["missed"]
        else "You touched every criterion. Add a concrete example and explain the trade-off."
    )
    turn = {**s["current"], **review, "answer": s["pending"], "tip": tip}
    return {"turns": [*s["turns"], turn], "difficulty": next_level, "current": None}


def report_agent(s):
    turns = s["turns"]
    lowest = sorted(turns, key=lambda t: t["score"])[:3]
    return {
        "summary": {
            "average": round(sum(t["score"] for t in turns) / len(turns)),
            "strongest": max(turns, key=lambda t: t["score"])["topic"],
            "review": [t["topic"] for t in lowest if t["missed"]],
            "covered": sum(len(t["covered"]) for t in turns),
            "total": sum(len(CARDS[t["id"]].criteria) for t in turns),
        }
    }


def build_graph():
    graph = StateGraph(State)
    for node in (
        resume_agent,
        question_agent,
        interview_agent,
        evaluation_agent,
        feedback_agent,
        report_agent,
    ):
        graph.add_node(node.__name__, node)
    graph.add_conditional_edges(
        START, lambda s: "interview_agent" if "pending" in s else "resume_agent"
    )
    graph.add_edge("resume_agent", "question_agent")
    graph.add_edge("question_agent", END)
    graph.add_edge("interview_agent", "evaluation_agent")
    graph.add_edge("evaluation_agent", "feedback_agent")
    graph.add_conditional_edges(
        "feedback_agent",
        lambda s: "report_agent" if len(s["turns"]) == s["count"] else "question_agent",
    )
    graph.add_edge("report_agent", END)
    return graph.compile()


GRAPH = build_graph()


def advance(state: State) -> State:
    # A developer's shell may enable LangSmith globally for unrelated projects.
    # Raw résumés and recorded answers must stay out of remote graph traces.
    with tracing_context(enabled=False):
        out = GRAPH.invoke(state)
    for private in ("resume", "pending", "assessment"):
        out.pop(private, None)
    return out
