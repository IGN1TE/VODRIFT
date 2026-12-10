import unittest

from app.services.assistant_commands import (
    AssistantCommand,
    AssistantCommandError,
    AssistantCommandRouter,
)


class AssistantCommandRouterTests(unittest.TestCase):
    def setUp(self):
        self.audit = []
        self.router = AssistantCommandRouter(audit=self.audit.append)
        self.router.register(AssistantCommand(
            "search_vods", "Search the active creator's VOD library.",
            lambda creator, args: {"creator": creator, "query": args.get("query", "")},
        ))
        self.router.register(AssistantCommand(
            "prepare_publish", "Prepare a publishing draft for review.",
            lambda creator, args: {"creator": creator, "draft": args},
            requires_confirmation=True,
        ))

    def test_only_registered_typed_commands_are_exposed(self):
        self.assertEqual([row["name"] for row in self.router.available_commands()],
                         ["prepare_publish", "search_vods"])
        with self.assertRaisesRegex(AssistantCommandError, "not allowlisted"):
            self.router.dispatch("run_shell", "creator-a", {"command": "whoami"})

    def test_commands_are_scoped_to_active_creator(self):
        result = self.router.dispatch("search_vods", "creator-a", {"query": "ranked"})
        self.assertEqual(result["creator"], "creator-a")
        self.assertEqual(self.audit[-1]["creator_id"], "creator-a")

    def test_consequential_command_requires_confirmation(self):
        with self.assertRaisesRegex(AssistantCommandError, "confirmation"):
            self.router.dispatch("prepare_publish", "creator-a", {"clip_id": "x"})
        result = self.router.dispatch(
            "prepare_publish", "creator-a", {"clip_id": "x"}, confirmed=True
        )
        self.assertEqual(result["draft"]["clip_id"], "x")
        self.assertTrue(self.audit[-1]["confirmed"])

    def test_creator_and_argument_validation(self):
        with self.assertRaisesRegex(AssistantCommandError, "creator"):
            self.router.dispatch("search_vods", " ")
        with self.assertRaisesRegex(AssistantCommandError, "arguments"):
            self.router.dispatch("search_vods", "creator-a", ["not", "an", "object"])

    def test_duplicate_and_unsafe_names_rejected(self):
        with self.assertRaises(AssistantCommandError):
            self.router.register(AssistantCommand("search_vods", "duplicate", lambda c, a: None))
        with self.assertRaises(AssistantCommandError):
            self.router.register(AssistantCommand("shell.exec", "unsafe", lambda c, a: None))


if __name__ == "__main__":
    unittest.main()
