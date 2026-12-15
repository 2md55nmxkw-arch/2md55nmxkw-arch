"""Regression checks for the public profile. No network, issues or state writes."""
import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build
import fetch
import interact


class ProfileTests(unittest.TestCase):
    def refresh(self, days):
        result = {"contributionsCollection": {"contributionCalendar": {"weeks": [{"contributionDays": days}]}}}
        with (patch.object(fetch, "gql", return_value=result),
              patch.object(fetch, "save_json") as save, patch("builtins.print"),
              patch.dict(os.environ, GITHUB_TOKEN="test"),
              patch.object(sys, "argv", ["fetch.py", "--activity-only"])):
            fetch.main()
            return save.call_args.args[1]

    def test_calendar(self):
        today = dt.datetime.now(dt.timezone.utc).date()
        days = [{"date": (today - dt.timedelta(days=i)).isoformat(), "contributionCount": 1}
                for i in range(84, -1, -1)]
        self.assertEqual(self.refresh(days), {"through": today.isoformat(),
                                             "week_contributions": 7, "activity": [1] * 84})
        self.assertEqual(self.refresh(days[:-1]), {})
        self.assertEqual(self.refresh([]), {})
        self.assertNotIn("repositories", fetch.QUERY)

    def test_failed_refresh(self):
        with (patch.object(fetch, "gql", side_effect=TimeoutError),
              patch.object(fetch, "save_json") as save, patch("builtins.print"),
              patch.dict(os.environ, GITHUB_TOKEN="test"),
              patch.object(sys, "argv", ["fetch.py", "--activity-only"])):
            fetch.main()
            save.assert_called_once_with("data.json", {})

    def test_interactions(self):
        for action in ("feed", "poke", "sing", "news"):
            with (self.subTest(action=action), tempfile.TemporaryDirectory() as tmp,
                  patch.dict(os.environ, TETO_TITLE="teto|" + action, TETO_USER="visitor",
                             RUNNER_TEMP=tmp, GITHUB_OUTPUT=""),
                  patch.object(interact, "save_json") as save, patch.object(interact, "fetch_avatar"),
                  patch.object(interact, "prune_avatars"), patch.object(build, "DATA", {})):
                interact.main()
                state = save.call_args.args[1]
                self.assertEqual(state["last_event"]["action"], action)
                self.assertIn(state["reply"], Path(tmp, "teto-reply.md").read_text(encoding="utf-8"))
                with patch.object(build, "STATE", state):
                    self.assertEqual(len(build.spoken_lines()), 3)

    def test_news_is_not_replayed(self):
        event = {"action": "news", "at": build.NOW.isoformat(), "user": "visitor"}
        with (patch.object(build, "STATE", {"last_event": event, "reply": "outdated news"}),
              patch.object(build, "DATA", {})):
            self.assertNotIn("outdated news", " ".join(build.spoken_lines()))


if __name__ == "__main__":
    unittest.main()
