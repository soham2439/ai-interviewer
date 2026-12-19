"""Check that disabled or malformed responses cannot become interview questions."""

import io
import json
import unittest
from typing import ClassVar
from unittest.mock import patch

from question_model import generate_question


class QuestionEndpointTests(unittest.TestCase):
    args: ClassVar[dict] = {
        "topic": "Docker",
        "difficulty": "Medium",
        "reference": "Docker builds images in layers using instructions.",
        "history": ["How does Docker build an image?"],
    }

    def test_no_remote_endpoint(self):
        for value in ("", "https://example.org/v1", "http://127.0.0.1@example.org/v1"):
            with (
                patch.dict("os.environ", QUESTION_MODEL_URL=value),
                patch("question_model.build_opener") as client,
            ):
                self.assertIsNone(generate_question(**self.args))
                client.assert_not_called()

    @patch.dict("os.environ", QUESTION_MODEL_URL="http://127.0.0.1:8002/v1")
    @patch("question_model.build_opener")
    def test_generated_prompt_and_checks(self, client):
        for candidate, valid in (
            ("How can Docker reuse layers after a code change?", True),
            ("How does Docker build an image?", False),
            ("What is the capital of France?", False),
            ("Can Docker cache layers? What are the risks?", False),
            ("What is Docker?\nAnswer: Anything?", False),
        ):
            response = {"choices": [{"message": {"content": candidate}}]}
            client.return_value.open.return_value = io.BytesIO(json.dumps(response).encode())
            self.assertEqual(generate_question(**self.args), candidate if valid else None)
            request = client.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url, "http://127.0.0.1:8002/v1/chat/completions")
            self.assertIn("Medium", json.loads(request.data)["messages"][1]["content"])
        client.return_value.open.side_effect = TimeoutError()
        self.assertIsNone(generate_question(**self.args))
