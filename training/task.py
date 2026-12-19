"""Technical questions from the application's audited catalog. Never read user sessions."""

from interviewer.catalog import CARDS
from question_model import prompt, valid_question

PORT = 8002
TOKENS = 100
HELD_OUT = {"Overfitting", "FastAPI", "Docker", "TCP"}

# Rephrase imperative prompts and make the requested topic explicit in ambiguous cases.
QUESTIONS = {
    "T-M1": "How do model complexity and data volume affect the bias-variance tradeoff?",
    "T-M3": "How does L1 regularization differ from L2 regularization?",
    "T-H1": "How does backpropagation use the chain rule to compute a hidden layer's gradient?",
    "T-H3": "How would you compare a transformer with an RNN on long sequences?",
    "T-H4": "Why does dropout reduce overfitting and how should its behavior change at inference?",
    "R01-H": "A SQL query still scans the whole table after indexing. How would you investigate?",
    "R04-E": "Why use transactions for funds transfers?",
    "R04-M": "How would you handle transactions that update one balance concurrently?",
    "R05-M": "How would you choose a lifetime for a dependency in ASP.NET Core?",
    "R07-H": "A detection model has high AP50 and low AP75. How would you diagnose the gap?",
    "R08-M": "How can changing the order of image channels degrade a deployed classifier?",
    "R09-E": "How does non-maximum suppression handle duplicate boxes?",
    "R10-M": "How would you apply geometric augmentation to images with labeled boxes?",
    "R10-H": "How would you test whether augmentation improves deployment robustness?",
    "R13-E": "Which checks should block a merge in a continuous delivery pipeline?",
    "R13-M": "How would you design a continuous delivery workflow with GitHub Actions?",
    "R13-H": "How can a continuous delivery pipeline contain a failed rollout?",
    "R15-H": "How can readiness probes prevent cascading failures during a database outage?",
    "R16-E": "Which signals would you monitor on a web service?",
    "R18-E": "How does a C++ smart pointer express ownership?",
    "R20-E": "How can two threads create a race condition that violates thread safety?",
    "R20-H": "How would you preserve thread safety while avoiding deadlocks across multiple locks?",
    "R22-E": "What roles do the two networks play in adversarial training?",
    "R23-E": "What is the role of vector search in passage retrieval?",
    "R23-M": "How would you use FAISS for retrieval in a question answering system?",
}


def examples(split):
    if split not in {"train", "test"}:
        raise ValueError(split)
    earlier = []
    for card in CARDS.values():
        if card.category != "Technical" or (card.topic in HELD_OUT) != (split == "test"):
            continue
        question = QUESTIONS.get(card.id, card.question)
        history = [q for topic, q in earlier if topic != card.topic][-2:]
        if len(earlier) % 3 == 0:
            history = []
        messages = prompt(card.topic, card.difficulty, card.passage, history)
        yield [*messages, {"role": "assistant", "content": question}]
        earlier.append((card.topic, question))


def score(candidate, sample):
    fields = dict(row.split(": ", 1) for row in sample[1]["content"].splitlines())
    history = fields["Earlier questions"].split(" | ")
    return {
        "single_question": candidate.endswith("?") and candidate.count("?") == 1,
        "passes_model_filter": valid_question(
            candidate, fields["Topic"], fields["Reference"], history
        ),
        "matches_reference_question": candidate == sample[-1]["content"],
    }
