# -*- coding: utf-8 -*-
"""统一规划智能体（compass.copilot）单元测试。"""
import copy
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass.copilot import build_proactive_greeting, run_copilot_turn
from compass.goal_agent import build_goal_plan, start_goal
from compass.state import DEFAULT_PROFILE


class TestCopilot(unittest.TestCase):
    def test_proactive_greeting_adapts_to_state(self):
        g_default = build_proactive_greeting(DEFAULT_PROFILE, None, {"checkins": []})
        self.assertIn("Career Compass 规划智能体", g_default["message"])
        self.assertEqual(len(g_default["suggestions"]), 4)

        goal = start_goal(build_goal_plan(DEFAULT_PROFILE, "backend", 30, 10), today=date(2026, 1, 1))
        g_behind = build_proactive_greeting(DEFAULT_PROFILE, goal, {"checkins": []}, today=date(2026, 3, 1))
        self.assertIn("落后", g_behind["message"])
        self.assertTrue(any("重排" in s for s in g_behind["suggestions"]))

    def test_profile_update_plus_goal_draft_chain(self):
        p = copy.deepcopy(DEFAULT_PROFILE)
        p["skills"] = []
        turn = run_copilot_turn(
            "我是软件工程本科，会 Python 和 SQL，想 12 周冲后端实习，每周 15 小时",
            profile=p,
        )
        self.assertTrue(turn["profile_changed"])
        self.assertIn("Python", turn["profile"]["skills"])
        self.assertIn("SQL", turn["profile"]["skills"])
        tool_names = [s["tool"] for s in turn["steps"]]
        self.assertIn("update_profile", tool_names)
        self.assertIn("parse_goal", tool_names)
        self.assertIn("build_learning_plan", tool_names)
        card_types = [c["type"] for c in turn["cards"]]
        self.assertIn("goal_draft", card_types)

    def test_checkin_chains_auto_review_and_replan(self):
        goal = start_goal(build_goal_plan(DEFAULT_PROFILE, "backend", 39, 10), today=date(2026, 1, 1))
        recorded = []

        def fake_checkin(cid, mins, note):
            recorded.append((cid, mins))
            return {"checkins": [{"date": "2026-03-01", "course_id": cid, "minutes": mins, "note": note}], "completed_courses": []}

        turn = run_copilot_turn(
            "今天学了 45 分钟 Java 程序设计，帮我打卡",
            profile=DEFAULT_PROFILE,
            goal=goal,
            progress={"checkins": [], "completed_courses": []},
            checkin_fn=fake_checkin,
            today=date(2026, 3, 1),
        )
        self.assertEqual(len(recorded), 1)
        self.assertEqual(recorded[0][1], 45)
        self.assertTrue(turn["goal_changed"])
        self.assertGreater(turn["goal"]["weekly_hours"], goal["weekly_hours"])
        tool_names = [s["tool"] for s in turn["steps"]]
        self.assertIn("record_checkin", tool_names)
        self.assertIn("auto_review_goal", tool_names)
        self.assertIn("checkin_done", [c["type"] for c in turn["cards"]])

    def test_export_report_and_compare_directions_cards(self):
        turn_exp = run_copilot_turn("帮我导出最新的职业规划 PDF 报告", profile=DEFAULT_PROFILE)
        self.assertIn("export_report", [c["type"] for c in turn_exp["cards"]])
        self.assertEqual(turn_exp["steps"][0]["tool"], "prepare_report_export")

        turn_cmp = run_copilot_turn("后端开发和大模型应用开发哪个更适合我？", profile=DEFAULT_PROFILE)
        self.assertIn("directions_list", [c["type"] for c in turn_cmp["cards"]])
        self.assertEqual(turn_cmp["steps"][0]["tool"], "compare_directions")


if __name__ == "__main__":
    unittest.main()
