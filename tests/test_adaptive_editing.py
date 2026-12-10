import unittest

from app.engine.detectors import Detection
from app.engine.adaptive_editing import suggest_adaptive_recipe


class AdaptiveEditingTests(unittest.TestCase):
    def test_defaults_are_valid_and_optional(self):
        recipe = suggest_adaptive_recipe()
        self.assertEqual(recipe["aspect_ratio"], "9:16")
        self.assertTrue(recipe["captions"])
        self.assertEqual(recipe["layout"], "gameplay_focus")

    def test_evidence_suggests_facecam_and_emphasis(self):
        evidence = [
            Detection(1, 2, "facecam_reaction", .8, "reaction", "vision"),
            Detection(2, 3, "clutch", .9, "clutch cue", "vision"),
        ]
        recipe = suggest_adaptive_recipe(evidence)
        self.assertEqual(recipe["layout"], "gameplay_with_facecam")
        self.assertEqual(recipe["zoom"], "emphasis")

    def test_creator_overrides_win(self):
        evidence = [Detection(1, 2, "clutch", .9, "clutch cue", "vision")]
        recipe = suggest_adaptive_recipe(evidence, overrides={"zoom": "none", "captions": False})
        self.assertEqual(recipe["zoom"], "none")
        self.assertFalse(recipe["captions"])

    def test_invalid_override_is_rejected(self):
        with self.assertRaises(ValueError):
            suggest_adaptive_recipe(overrides={"layout": "surprise"})


if __name__ == "__main__":
    unittest.main()
