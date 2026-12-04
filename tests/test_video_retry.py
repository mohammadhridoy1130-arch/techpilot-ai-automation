import unittest
from unittest.mock import patch

import video


class TemporaryGeminiError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def generate_content(self, **kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes):
        self.models = FakeModels(outcomes)


class GeminiVisionRetryTests(unittest.TestCase):
    @patch("video.time.sleep")
    def test_retries_temporary_503_then_succeeds(self, sleep):
        expected = object()
        client = FakeClient([
            TemporaryGeminiError(503, "503 UNAVAILABLE"),
            expected,
        ])

        result = video.gemini_vision_generate_with_retry(
            client, model="test-model", contents=[]
        )

        self.assertIs(result, expected)
        self.assertEqual(client.models.calls, 2)
        sleep.assert_called_once_with(3)

    @patch("video.time.sleep")
    def test_does_not_retry_permanent_400(self, sleep):
        client = FakeClient([TemporaryGeminiError(400, "400 INVALID_ARGUMENT")])

        with self.assertRaises(TemporaryGeminiError):
            video.gemini_vision_generate_with_retry(
                client, model="test-model", contents=[]
            )

        self.assertEqual(client.models.calls, 1)
        sleep.assert_not_called()

    @patch("video.time.sleep")
    def test_stops_after_five_temporary_failures(self, sleep):
        client = FakeClient([
            TemporaryGeminiError(503, "503 UNAVAILABLE") for _ in range(5)
        ])

        with self.assertRaises(TemporaryGeminiError):
            video.gemini_vision_generate_with_retry(
                client, model="test-model", contents=[]
            )

        self.assertEqual(client.models.calls, 5)
        self.assertEqual([call.args[0] for call in sleep.call_args_list],
                         [3, 6, 12, 24])


if __name__ == "__main__":
    unittest.main()
