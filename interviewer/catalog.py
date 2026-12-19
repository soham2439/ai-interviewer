"""Curated passages act as both retrieval documents and inspectable rubrics."""

import re
from dataclasses import dataclass

from .legacy import ANSWER_RUBRICS, QUESTION_BANK

LEVELS = ("Easy", "Medium", "Hard")
ROLES = ("Machine learning", "Backend", "Computer vision", "DevOps", "Software engineering")

# Match whole skills, including the punctuation in C++ and C#.
SKILLS = {
    "Machine learning": [
        "PyTorch",
        "Keras",
        "scikit-learn",
        "TensorFlow",
        "Transformers",
        "BERT",
        "CNN",
        "RNN",
        "GAN",
        "FAISS",
        "LangGraph",
        "machine learning",
    ],
    "Backend": [
        "SQL",
        "FastAPI",
        "Pydantic",
        "PostgreSQL",
        "SQLAlchemy",
        "Redis",
        "ASP.NET Core",
        "REST",
        "C#",
        "database",
    ],
    "Computer vision": [
        "OpenCV",
        "YOLO",
        "RF-DETR",
        "Detectron2",
        "object detection",
        "computer vision",
        "TFOD",
    ],
    "DevOps": [
        "Azure",
        "Docker",
        "Portainer",
        "NGINX",
        "HAProxy",
        "GitHub Actions",
        "CI/CD",
        "Git",
    ],
    "Software engineering": [
        "Python",
        "C++",
        "DSA",
        "OOP",
        "networks",
        "operating systems",
        "SDLC",
    ],
}


def skills_in(text: str) -> list[str]:
    found = []
    for skills in SKILLS.values():
        for skill in skills:
            pattern = re.escape(skill).replace(r"\-", r"[- ]?").replace(r"\ ", r"\s+")
            if re.search(rf"(?<!\w){pattern}s?(?!\w)", text, re.IGNORECASE):
                found.append(skill)
    return found


@dataclass(frozen=True)
class Card:
    id: str
    category: str
    difficulty: str
    topic: str
    question: str
    criteria: tuple[str, ...]
    tags: str

    @property
    def passage(self) -> str:
        return self.topic + ". " + ". ".join(self.criteria) + "."


# Topic order follows the original desktop question bank. Each row links its
# question to the original rubric explicitly rather than via substring matches.
ML = [
    ("overfitting", "scikit-learn"),
    ("precision and recall", "object detection YOLO"),
    ("neural network", "Keras PyTorch TensorFlow"),
    ("supervised and unsupervised", "scikit-learn"),
    ("confusion matrix", "scikit-learn"),
    ("bias-variance tradeoff", "scikit-learn"),
    ("gradient descent", "PyTorch TensorFlow"),
    ("l1 and l2 regularization", "Keras"),
    ("decision trees", "scikit-learn"),
    ("convolutional neural network", "CNN computer vision OpenCV"),
    ("backpropagation", "PyTorch Keras"),
    ("recommendation system", "FAISS"),
    ("transformer", "Transformers BERT RNN"),
    ("dropout", "PyTorch Keras"),
    ("class imbalance", "object detection RF-DETR"),
]

# Additional scenarios. Separate prompts per level make the amount of reasoning
# requested explicit. A topic is only used once in a session.
SCENARIOS = [
    (
        "Backend",
        "SQL indexes",
        "PostgreSQL SQLAlchemy database",
        "How does a SQL index speed up a lookup?",
        "How would you decide whether to index a high-traffic SQL column?",
        "A PostgreSQL query still scans a table after indexing. How would you investigate?",
        (
            "A B-tree index narrows the rows searched",
            "Selective filters or joins benefit most",
            "Extra storage and slower writes are trade-offs",
            "Check the query plan with EXPLAIN",
        ),
    ),
    (
        "Backend",
        "FastAPI",
        "REST Python Pydantic",
        "What happens when a FastAPI request body reaches a Pydantic model?",
        "How would you validate incoming JSON and shape a safe FastAPI response?",
        "How would you evolve a FastAPI contract without breaking older clients?",
        (
            "Type annotations define the schema",
            "Pydantic validates request data",
            "An invalid request normally returns a 422 error",
            "Response models filter output fields",
        ),
    ),
    (
        "Backend",
        "Redis",
        "caching database",
        "How can Redis reduce database reads?",
        "How would you keep cached Redis values fresh after writes?",
        "How would you prevent a cache stampede on a Redis hot key?",
        (
            "Read the cache before querying the database",
            "Populate the cache on a miss",
            "Use a TTL and invalidate stale keys after writes",
            "Lock or coalesce concurrent refreshes",
        ),
    ),
    (
        "Backend",
        "Transactions",
        "SQL PostgreSQL SQLAlchemy",
        "Why wrap a funds transfer in a database transaction?",
        "How would you handle concurrent balance updates in SQL?",
        "How do you preserve consistency across concurrent transactions and retries?",
        (
            "Commit both writes atomically",
            "Roll back on failure",
            "Use row locks or serializable isolation for concurrency",
            "Retry conflicts with an idempotency key",
        ),
    ),
    (
        "Backend",
        "Dependency injection",
        "ASP.NET Core C# OOP",
        "What does dependency injection do for a service?",
        "How would you choose a service lifetime in ASP.NET Core?",
        "How would you diagnose a singleton holding request state across users?",
        (
            "Supply dependencies through a constructor",
            "Register services in a container",
            "Scoped instances normally live for one request",
            "Singletons must avoid shared mutable request state",
        ),
    ),
    (
        "Backend",
        "Async I/O",
        "Python FastAPI REST",
        "When is async useful for a Python API?",
        "Why does a blocking call slow down concurrent FastAPI requests?",
        "How would you isolate CPU-heavy inference from an async Python API?",
        (
            "Await nonblocking network I/O",
            "The event loop schedules other tasks while waiting",
            "Blocking calls stall the loop",
            "Offload CPU work to a process or queue",
        ),
    ),
    (
        "Computer vision",
        "Detection overlap",
        "YOLO object detection TFOD RF-DETR Detectron2",
        "How is intersection over union computed for two boxes?",
        "How does an IoU threshold affect a detector's evaluation?",
        "How would you diagnose high AP50 but low AP75 for an object detector?",
        (
            "IoU divides intersection area by union area",
            "Match predictions to labeled boxes by class",
            "A stricter threshold demands tighter localization",
            "Inspect box alignment and annotation quality",
        ),
    ),
    (
        "Computer vision",
        "Image preprocessing",
        "OpenCV CNN",
        "How would you prepare an OpenCV image for a classifier?",
        "Why can changing channel order degrade a classifier in production?",
        "How would you debug a train-serving mismatch in an OpenCV pipeline?",
        (
            "OpenCV commonly reads BGR channels",
            "Convert to RGB if the model expects it",
            "Match training resize and normalization",
            "Compare tensors on a fixed reference image",
        ),
    ),
    (
        "Computer vision",
        "Duplicate boxes",
        "YOLO NMS RF-DETR",
        "Why do object detectors use non-maximum suppression?",
        "How does non-maximum suppression remove duplicate detections?",
        "How would you tune NMS for closely spaced objects in a crowded scene?",
        (
            "Sort boxes by confidence score",
            "Keep the highest scoring box",
            "Suppress overlapping boxes above an IoU threshold within a class",
            "Check recall in crowded scenes when tuning the threshold",
        ),
    ),
    (
        "Computer vision",
        "Augmentation",
        "CNN Detectron2 TFOD TensorFlow",
        "What is image augmentation?",
        "How do you augment labeled images for object detection?",
        "How would you test whether augmentations improve deployment robustness?",
        (
            "Random transforms increase training diversity",
            "Transform bounding boxes with the image",
            "Preserve class labels under valid transformations",
            "Measure performance on untouched validation data",
        ),
    ),
    (
        "Computer vision",
        "DETR matching",
        "RF-DETR Transformers object detection",
        "What is the role of object queries in DETR?",
        "How does DETR pair predictions with labeled objects during training?",
        "How does one-to-one matching affect duplicate predictions in DETR?",
        (
            "Object queries produce candidate detections",
            "Hungarian matching assigns predictions to targets",
            "The cost uses class and box information",
            "Unmatched predictions learn to predict no object",
        ),
    ),
    (
        "DevOps",
        "Docker",
        "Portainer Azure",
        "What is the difference between a Docker image and a container?",
        "How would you reduce Docker image size and keep builds repeatable?",
        "How would you design a reproducible Docker deployment with rollback?",
        (
            "Images contain read-only filesystem layers",
            "Containers run instances with a writable layer",
            "Use a multi-stage build to remove build dependencies",
            "Pin image digests for repeatable deployments",
        ),
    ),
    (
        "DevOps",
        "Continuous delivery",
        "GitHub Actions CI/CD Git Azure",
        "What should happen in CI when a pull request opens?",
        "How would you design a GitHub Actions deployment workflow?",
        "How would you stop a failed rollout from affecting all production traffic?",
        (
            "Run automated tests on pull requests",
            "Build and version one artifact",
            "Check staging or canary health before promotion",
            "Roll back to a known good version",
        ),
    ),
    (
        "DevOps",
        "Load balancing",
        "NGINX HAProxy Azure",
        "What does a reverse proxy do?",
        "How would you balance traffic across API replicas?",
        "How would you drain a failing backend without dropping active requests?",
        (
            "A reverse proxy forwards requests to upstream servers",
            "Use round robin or least connections",
            "Health checks remove unhealthy replicas",
            "Drain existing connections before shutdown",
        ),
    ),
    (
        "DevOps",
        "Readiness probes",
        "Docker Azure",
        "How does readiness differ from liveness?",
        "How should a backend signal it is ready after startup?",
        "How would you prevent cascading restarts during a database outage?",
        (
            "Readiness controls traffic routing",
            "Liveness detects when a process needs a restart",
            "Use a startup grace period for slow initialization",
            "Avoid external dependencies in liveness checks",
        ),
    ),
    (
        "DevOps",
        "Service monitoring",
        "Azure NGINX",
        "Which signals would you monitor on a web API?",
        "How would you investigate an increase in API tail latency?",
        "How would you isolate a latency regression across distributed services?",
        (
            "Track request rate and error rate",
            "Measure p95 or p99 latency",
            "Inspect resource saturation",
            "Correlate traces and logs by request ID",
        ),
    ),
    (
        "Software engineering",
        "Python iterators",
        "Python",
        "How does a Python iterator work?",
        "When would a generator be preferable to a Python list?",
        "How would you process a file larger than memory with Python generators?",
        (
            "An iterator provides values through next",
            "StopIteration marks the end",
            "A generator yields values lazily",
            "Streaming items reduces peak memory",
        ),
    ),
    (
        "Software engineering",
        "Ownership",
        "C++ OOP",
        "What does a C++ smart pointer own?",
        "How do unique_ptr and shared_ptr manage object lifetimes?",
        "How do you prevent memory leaks from shared pointer cycles?",
        (
            "RAII ties cleanup to object lifetime",
            "A unique_ptr has exclusive ownership",
            "A shared_ptr uses a reference count",
            "A weak_ptr can break cycles",
        ),
    ),
    (
        "Software engineering",
        "Hash tables",
        "DSA C++ Python",
        "How does a hash table find a key?",
        "How do collisions affect hash table performance?",
        "How would you keep lookup costs stable as a hash table grows?",
        (
            "A hash function maps keys to buckets",
            "Resolve collisions with chaining or probing",
            "Average lookup is constant time",
            "Resize when the load factor grows",
        ),
    ),
    (
        "Software engineering",
        "Thread safety",
        "operating systems C# C++",
        "What is a race condition?",
        "How would you protect a counter updated by multiple threads?",
        "How would you avoid deadlocks when acquiring multiple locks?",
        (
            "Concurrent access to shared mutable state can race",
            "Protect critical sections with a mutex",
            "Use atomic operations for simple updates",
            "Acquire locks in a consistent order",
        ),
    ),
    (
        "Software engineering",
        "TCP",
        "networks REST",
        "Why does TCP use sequence numbers?",
        "How does TCP deliver bytes reliably over an unreliable network?",
        "What happens to throughput when packets are lost over a long-distance TCP connection?",
        (
            "Sequence numbers preserve byte order",
            "Acknowledgments indicate receipt",
            "Retransmissions recover lost data",
            "Congestion control may reduce the sending rate",
        ),
    ),
    (
        "Machine learning",
        "Adversarial training",
        "GAN PyTorch",
        "What do the two networks in a GAN do?",
        "Why do generator and discriminator updates alternate?",
        "How would you diagnose mode collapse during GAN training?",
        (
            "A generator synthesizes samples from noise",
            "A discriminator predicts real versus generated",
            "Training alternates competing objectives",
            "Monitor sample diversity to spot mode collapse",
        ),
    ),
    (
        "Machine learning",
        "Retrieval",
        "FAISS LangGraph",
        "How does vector search retrieve a passage?",
        "How would you use FAISS to ground an answer in documents?",
        "How would you diagnose retrieval failures in a RAG system?",
        (
            "Embed document chunks and queries consistently",
            "Rank vectors by similarity",
            "Provide retrieved passages as context",
            "Measure recall at k against labeled queries",
        ),
    ),
]

STORY = (
    "Explain the situation or project context",
    "Identify your goal or responsibility",
    "Describe the action you took and why",
    "Show a concrete result or lesson learned",
)
PLAN = (
    "Clarify requirements and constraints",
    "Assess risks and prioritize the impact",
    "Communicate a plan to the team",
    "Check the outcome and adjust",
)
STORY_KEYS = {
    "Tell me about yourself": "tell me about yourself",
    "Why should": "why should we hire you",
    "What are your strengths": "strengths and weaknesses",
    "Describe a challenging": "challenging project",
    "Tell me about a time you had a disagreement": "disagreement with teammate",
    "Tell me about a time you failed": "failed at something",
    "How do you handle pressure": "pressure during deadlines",
    "What would you do if you discovered": "critical bug",
    "How would you explain": "complex technical concept",
}


def catalog():
    ml = iter(ML)
    for category, levels in QUESTION_BANK.items():
        for level, questions in levels.items():
            for i, question in enumerate(questions):
                id_ = f"{category[0]}-{level[0]}{i + 1}"
                if category == "Technical":
                    key, tags = next(ml)
                    criteria = ANSWER_RUBRICS[key]
                    topic = key.capitalize()
                    tags += " Machine learning"
                else:
                    key = next((v for k, v in STORY_KEYS.items() if question.startswith(k)), "")
                    criteria = ANSWER_RUBRICS.get(key, STORY if category == "Behavioral" else PLAN)
                    topic = key.capitalize() or f"{category} practice {level[0]}{i + 1}"
                    tags = category
                yield Card(id_, category, level, topic, question, tuple(criteria), tags)

    for i, (role, topic, tags, *prompts, criteria) in enumerate(SCENARIOS, 1):
        for level, prompt in zip(LEVELS, prompts, strict=True):
            yield Card(
                f"R{i:02}-{level[0]}", "Technical", level, topic, prompt, criteria, f"{role} {tags}"
            )


CARDS = {c.id: c for c in catalog()}
