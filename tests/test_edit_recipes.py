import tempfile
import unittest
from pathlib import Path

from app.services.creator_profiles import CreatorProfileStore
from app.services.edit_recipes import EditRecipeStore


class EditRecipeStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "vodrift.db"
        CreatorProfileStore(self.database).save_profile("creator-a", "Creator A")
        CreatorProfileStore(self.database).save_profile("creator-b", "Creator B")
        self.store = EditRecipeStore(self.database)

    def tearDown(self):
        self.temp.cleanup()

    def test_recipe_round_trip_and_update(self):
        recipe_id = self.store.save_recipe("creator-a", "Punchy", {"crop": "center", "captions": True})
        same_id = self.store.save_recipe("creator-a", "Punchy", {"crop": "face", "captions": False})
        self.assertEqual(recipe_id, same_id)
        rows = self.store.list_recipes("creator-a")
        self.assertEqual(rows[0]["recipe"], {"crop": "face", "captions": False})
        self.assertEqual(self.store.list_recipes("creator-b"), [])

    def test_variant_group_keeps_named_non_destructive_alternatives(self):
        group = self.store.create_variant_group("creator-a", "clip-17", "Short-form tests")
        self.store.add_variant("creator-a", group, "Tight crop", {"crop": "face"})
        self.store.add_variant("creator-a", group, "Split screen", {"layout": "split"}, status="rendered")
        variants = self.store.list_variants("creator-a", group)
        self.assertEqual([item["name"] for item in variants], ["Tight crop", "Split screen"])
        self.assertEqual(variants[1]["status"], "rendered")
        self.assertEqual(self.store.list_variants("creator-b", group), [])

    def test_creator_cannot_add_to_another_creators_group(self):
        group = self.store.create_variant_group("creator-a", "clip-1", "A")
        with self.assertRaisesRegex(ValueError, "not found"):
            self.store.add_variant("creator-b", group, "Intrusion", {})

    def test_invalid_recipe_and_status_rejected(self):
        with self.assertRaises(ValueError):
            self.store.save_recipe("creator-a", "Bad", {"weight": float("nan")})
        group = self.store.create_variant_group("creator-a", "clip-1", "A")
        with self.assertRaises(ValueError):
            self.store.add_variant("creator-a", group, "Bad", {}, status="published")


if __name__ == "__main__":
    unittest.main()
