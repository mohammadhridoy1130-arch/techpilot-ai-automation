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
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs["model"])
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeClient:
    def __init__(self, outcomes):
        self.models = FakeModels(outcomes)


class GeminiVisionFallbackTests(unittest.TestCase):
    @patch.dict("os.environ", {
        "GEMINI_VISION_MODEL": "primary-model",
        "GEMINI_VISION_FALLBACK_MODEL": "fallback-model",
    })
    @patch("video.time.sleep")
    def test_switches_to_fallback_after_primary_503(self, sleep):
        expected = object()
        # The primary gets three total attempts (two retries), then fallback is tried.
        client = FakeClient([
            TemporaryGeminiError(503, "503 UNAVAILABLE"),
            TemporaryGeminiError(503, "503 UNAVAILABLE"),
            TemporaryGeminiError(503, "503 UNAVAILABLE"),
            expected,
        ])

        result = video.gemini_vision_generate_with_retry(
            client, model="primary-model", contents=[]
        )

        self.assertIs(result, expected)
        self.assertEqual(client.models.calls,
                         ["primary-model", "primary-model", "primary-model", "fallback-model"])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 4])

    @patch.dict("os.environ", {
        "GEMINI_VISION_MODEL": "primary-model",
        "GEMINI_VISION_FALLBACK_MODEL": "fallback-model",
    })
    @patch("video.time.sleep")
    def test_does_not_retry_permanent_400(self, sleep):
        client = FakeClient([
            TemporaryGeminiError(400, "400 INVALID_ARGUMENT")
        ])

        with self.assertRaises(TemporaryGeminiError):
            video.gemini_vision_generate_with_retry(
                client, model="primary-model", contents=[]
            )

        self.assertEqual(client.models.calls, ["primary-model"])
        sleep.assert_not_called()

    @patch.dict("os.environ", {
        "GEMINI_VISION_MODEL": "primary-model",
        "GEMINI_VISION_FALLBACK_MODEL": "fallback-model",
    })
    @patch("video.time.sleep")
    def test_fails_safely_if_both_models_unavailable(self, sleep):
        client = FakeClient([
            TemporaryGeminiError(503, "503 UNAVAILABLE") for _ in range(6)
        ])

        with self.assertRaisesRegex(RuntimeError, "primary and fallback"):
            video.gemini_vision_generate_with_retry(
                client, model="primary-model", contents=[]
            )

        self.assertEqual(client.models.calls,
                         ["primary-model"] * 3 + ["fallback-model"] * 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list],
                         [2, 4, 2, 4])


if __name__ == "__main__":
    unittest.main()
