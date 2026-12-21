import json
from pathlib import Path
import subprocess
import sys
import unittest

from handoffpilot_mcp.core import create
from handoffpilot_mcp.resume_markdown import render_resume


class ResumeMarkdownTests(unittest.TestCase):
    def test_cli_shows_priority_acceptance_and_freshness(self):
        state = create({
            "goal": "Review <notes>",
            "scope": "Receipt export",
            "status": "in_progress",
            "next_steps": [
                {"id": "b", "step": "Later", "acceptance": "Compare reports"},
                {"id": "a", "step": "First", "acceptance": "Show result"},
            ],
        })
        payload = {
            "state": state,
            "current": {"snapshot_hash": "0" * 64},
            "review": {"head": state["head"], "steps": {
                "a": {"priority": 1}, "b": {"priority": 4},
            }},
        }
        result = subprocess.run(
            [sys.executable, "-m", "handoffpilot_mcp", "resume-markdown"],
            input=json.dumps(payload).encode(), capture_output=True, check=True,
            cwd=Path(__file__).resolve().parents[1],
        )
        out = result.stdout.decode()
        self.assertIn("**Freshness:** stale", out)
        self.assertIn("Acceptance: Show result", out)
        self.assertIn("&#60;notes&#62;", out)
        self.assertNotIn("<notes>", out)
        self.assertLess(out.index("P1 / a"), out.index("P4 / b"))

    def test_explicit_budget_does_not_drop_records(self):
        state = create({"goal": "A" * 1500, "scope": "Receipt", "status": "planned"})
        with self.assertRaisesRegex(ValueError, "nothing was omitted"):
            render_resume(state, max_chars=1000)
