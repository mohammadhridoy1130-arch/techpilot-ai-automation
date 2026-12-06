import unittest
from unittest.mock import patch

import video


class CaptionTimestampTests(unittest.TestCase):
    def test_ass_timestamp_formats_minutes_seconds_and_centiseconds(self):
        self.assertEqual(video.stamp(0), "0:00:00.00")
        self.assertEqual(video.stamp(65.239), "0:01:05.24")
        self.assertEqual(video.stamp(3661.999), "1:01:02.00")

    def test_ass_timestamp_clamps_negative_values(self):
        self.assertEqual(video.stamp(-1), "0:00:00.00")



class ThumbnailStyleTests(unittest.TestCase):
    def test_automation_topic_uses_workflow_graphics_palette(self):
        category, accent, accent2, motif = video.thumbnail_style(
            "AI Automation", "Automate repetitive tasks"
        )
        self.assertEqual(category, "AUTOMATION")
        self.assertEqual(motif, "flow")
        self.assertNotEqual(accent, accent2)

    def test_productivity_topic_uses_task_graphics(self):
        category, _, _, motif = video.thumbnail_style(
            "Productivity", "Clean up meeting transcripts in one click"
        )
        self.assertEqual(category, "PRODUCTIVITY")
        self.assertEqual(motif, "task")

    def test_software_topic_uses_app_window_graphics(self):
        category, _, _, motif = video.thumbnail_style(
            "Useful Software", "A better spreadsheet app"
        )
        self.assertEqual(category, "SOFTWARE")
        self.assertEqual(motif, "window")

    def test_unknown_technology_topic_has_safe_default(self):
        category, _, _, motif = video.thumbnail_style(
            "Technology", "A new computing idea"
        )
        self.assertEqual(category, "AI & TECH")
        self.assertEqual(motif, "chip")



class MotionGraphicsFallbackTests(unittest.TestCase):
    def test_motion_graphic_scene_is_created_as_vertical_video(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "motion.mp4"
            hit = video.create_motion_graphic_scene(
                "Clean up a messy email inbox with an AI assistant",
                "email inbox workflow", target, 1.2, 1
            )
            self.assertTrue(target.exists())
            self.assertGreater(target.stat().st_size, 1000)
            self.assertEqual(hit["pageURL"], "generated://techpilot-ai/full-motion-graphics")
            self.assertEqual(hit["id"], "motion-graphics-1")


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
        # One retry for the primary, then one fallback attempt.
        client = FakeClient([
            TemporaryGeminiError(503, "503 UNAVAILABLE"),
            TemporaryGeminiError(503, "503 UNAVAILABLE"),
            expected,
        ])

        result = video.gemini_vision_generate_with_retry(
            client, model="primary-model", contents=[]
        )

        self.assertIs(result, expected)
        self.assertEqual(client.models.calls,
                         ["primary-model", "primary-model", "fallback-model"])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [3])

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
            TemporaryGeminiError(503, "503 UNAVAILABLE"),
            TemporaryGeminiError(503, "503 UNAVAILABLE"),
            TemporaryGeminiError(503, "503 UNAVAILABLE"),
        ])

        with self.assertRaisesRegex(video.GeminiVisionUnavailable, "primary and fallback"):
            video.gemini_vision_generate_with_retry(
                client, model="primary-model", contents=[]
            )

        self.assertEqual(client.models.calls,
                         ["primary-model", "primary-model", "fallback-model"])
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [3])


class NarrationDurationTests(unittest.TestCase):
    def test_short_narration_gets_pitch_preserving_slowdown_plan(self):
        factor, target = video.narration_tempo_plan(41.1)
        self.assertAlmostEqual(target, 46.0)
        self.assertAlmostEqual(factor, 41.1 / 46.0)
        self.assertLess(factor, 1.0)

    def test_long_narration_gets_speedup_plan(self):
        factor, target = video.narration_tempo_plan(61.0)
        self.assertAlmostEqual(target, 59.0)
        self.assertAlmostEqual(factor, 61.0 / 59.0)
        self.assertGreater(factor, 1.0)

    def test_duration_already_in_range_is_unchanged(self):
        self.assertIsNone(video.narration_tempo_plan(52.0))

    def test_extremely_short_narration_fails_clearly(self):
        with self.assertRaisesRegex(RuntimeError, "too far"):
            video.narration_tempo_plan(35.0)


class PixabaySceneSearchTests(unittest.TestCase):
    def test_corrects_common_dhaka_spelling_drift(self):
        self.assertEqual(video.normalize_pixabay_query("busy daca street"),
                         "busy Dhaka street")

    def test_dhaka_rickshaw_scene_gets_specific_fallbacks(self):
        terms = video.build_scene_search_terms(
            "daca busy street traffic",
            "Busy Dhaka street traffic with rickshaws"
        )
        self.assertIn("rickshaw", terms)
        self.assertIn("Dhaka traffic", terms)
        self.assertIn("Bangladesh street", terms)

    def test_scene_search_terms_keep_planned_and_spoken_context(self):
        terms = video.build_scene_search_terms(
            "person using spreadsheet",
            "A shop owner creates an invoice"
        )
        self.assertTrue(any("spreadsheet" in term.lower() for term in terms))
        self.assertTrue(any("invoice" in term.lower() for term in terms))


class GeminiQuotaFallbackTests(unittest.TestCase):
    def test_detects_project_quota_exhaustion(self):
        error = TemporaryGeminiError(429, "429 RESOURCE_EXHAUSTED quota exceeded")
        self.assertTrue(video.is_gemini_quota_error(error))

    def test_does_not_treat_service_unavailable_as_quota(self):
        error = TemporaryGeminiError(503, "503 UNAVAILABLE")
        self.assertFalse(video.is_gemini_quota_error(error))

    def test_pixabay_tag_relevance_ignores_filler_words(self):
        hit = {"tags": "rickshaw, driver, smartphone, street, traffic"}
        score, matched = video.pixabay_tag_relevance(
            "rickshaw driver looking at a smartphone",
            "The driver is looking at a smartphone instead of a map",
            hit,
        )
        self.assertGreaterEqual(score, 3)
        self.assertIn("rickshaw", matched)
        self.assertIn("smartphone", matched)

    def test_unrelated_pixabay_tags_do_not_pass_relevance_gate(self):
        hit = {"tags": "abstract technology, glowing brain, digital network"}
        score, _ = video.pixabay_tag_relevance(
            "rickshaw driver looking at a smartphone",
            "A rickshaw driver checks a phone",
            hit,
        )
        self.assertLess(score, 2)


if __name__ == "__main__":
    unittest.main()
