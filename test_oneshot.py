import unittest
from unittest.mock import patch
import bot
import github_handler


class TestOneshotProgrammatic(unittest.TestCase):
    def test_parse_markers_plain_and_starred(self):
        clean, starred, is_idea = bot.parse_markers("Pay car registration #!")
        self.assertEqual(clean, "Pay car registration")
        self.assertTrue(starred)
        self.assertFalse(is_idea)

        clean, starred, is_idea = bot.parse_markers("Buy milk #1")
        self.assertEqual(clean, "Buy milk")
        self.assertFalse(starred)
        self.assertFalse(is_idea)

    def test_parse_markers_idea_prefix(self):
        clean, starred, is_idea = bot.parse_markers("idea: Build a laser cutter")
        self.assertEqual(clean, "Build a laser cutter")
        self.assertFalse(starred)
        self.assertTrue(is_idea)

    def test_github_pick_next_issue_prefers_next_label(self):
        issues = [
            {"number": 1, "title": "Oldest issue", "labels": []},
            {"number": 5, "title": "Labeled next", "labels": [{"name": "Next"}]},
        ]
        picked = github_handler.pick_next_issue(issues)
        self.assertEqual(picked["number"], 5)

    def test_github_pick_next_issue_falls_back_to_lowest_number(self):
        issues = [
            {"number": 7, "title": "Newer", "labels": [{"name": "enhancement"}]},
            {"number": 3, "title": "Oldest", "labels": []},
        ]
        picked = github_handler.pick_next_issue(issues)
        self.assertEqual(picked["number"], 3)

    def test_github_pick_next_issue_empty(self):
        self.assertIsNone(github_handler.pick_next_issue([]))

    def test_format_tasks_for_briefing(self):
        data = {
            "today": "2026-12-12",
            "chores_due": [{"title": "Feed the animals (AM)", "due": "2026-12-12"}],
            "todo": [{"title": "Taxes", "due": "2026-12-14"}],
            "active_focus": [{"title": "Hypewriter (#3): Test sync checks"}],
        }
        text = bot.format_tasks_for_briefing(data)
        self.assertIn("Feed the animals (AM)", text)
        self.assertIn("Taxes [due 2026-12-14]", text)
        self.assertIn("Hypewriter (#3)", text)

    @patch("bot.github_handler.get_active_projects_summary", return_value="• Hypewriter (#3): Test sync")
    @patch("bot.tasks_handler.get_morning_briefing_tasks", return_value={
        "today": "2026-12-12",
        "chores_due": [],
        "todo": [{"title": "Taxes", "due": "2026-12-14"}],
        "active_focus": [],
    })
    @patch("bot.reality_handler.get_today_events", return_value="Your calendar is clear today.")
    @patch("bot.reality_handler.get_weather", return_value="Sunny 28°C")
    def test_build_morning_briefing_text(self, *_mocks):
        msg = bot.build_morning_briefing_text()
        self.assertIn("Morning Coffee Briefing", msg)
        self.assertIn("Sunny 28°C", msg)
        self.assertIn("Taxes [due 2026-12-14]", msg)
        self.assertIn("Hypewriter (#3)", msg)


if __name__ == "__main__":
    unittest.main()
