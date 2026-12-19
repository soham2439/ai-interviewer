"""Probe the running adapter through its chat endpoint with a held-out fixture."""

import json
import os
from urllib.request import Request, urlopen

from .task import MODEL_NAME, PORT, TOKENS, examples, score


def check_service(generator):
    """Validate the actual app client and the loaded model without a second GPU process."""
    import socket
    import threading
    import time
    from unittest.mock import patch

    import uvicorn

    from question_model import generate_question

    from .serve import create_app

    fixture = next(examples("test"))
    fields = dict(row.split(": ", 1) for row in fixture[1]["content"].splitlines())
    history = fields["Earlier questions"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        endpoint = f"http://127.0.0.1:{sock.getsockname()[1]}/v1"
        server = uvicorn.Server(uvicorn.Config(create_app(generator), log_level="error"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError("Local adapter did not start")
            with patch.dict(os.environ, QUESTION_MODEL_URL=endpoint, QUESTION_MODEL=MODEL_NAME):
                question = generate_question(
                    topic=fields["Topic"],
                    difficulty=fields["Difficulty"],
                    reference=fields["Reference"],
                    history=[] if history == "None" else history.split(" | "),
                )
            if not question:
                raise RuntimeError("The model client rejected the generated question")
            print("Local adapter response accepted by question_model:", question)
        finally:
            server.should_exit = True
            worker.join(timeout=10)


def main():
    endpoint = os.getenv("QUESTION_MODEL_URL", f"http://127.0.0.1:{PORT}/v1").rstrip("/")
    fixture = next(examples("test"))
    payload = {
        "model": os.getenv("QUESTION_MODEL", MODEL_NAME),
        "messages": fixture[:-1],
        "temperature": 0,
        "max_tokens": TOKENS,
    }
    request = Request(
        endpoint + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=120) as response:
        result = json.load(response)
    candidate = result["choices"][0]["message"]["content"].strip()
    checks = score(candidate, fixture)
    print(
        json.dumps({"model": result["model"], "prediction": candidate, "checks": checks}, indent=2)
    )
    if not checks["passes_model_filter"]:
        raise SystemExit("The adapter responded but its prediction did not pass the fixture check.")


if __name__ == "__main__":
    main()
