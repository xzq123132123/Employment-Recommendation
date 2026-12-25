# -*- coding: utf-8 -*-
"""目标学习 Agent 的规划 / 复盘 / 重排单元测试。"""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass.goal_agent import build_goal_plan, replan_goal, review_goal, start_goal
from compass.state import DEFAULT_PROFILE


class TestGoalAgent(unittest.TestCase):
    def test_feasibility(self):
        tight = build_goal_plan(DEFAULT_PROFILE, "backend", 12, 10)
        self.assertFalse(tight["feasible"])
        self.assertEqual(tight["estimated_weeks"], 39)
        ok = build_goal_plan(DEFAULT_PROFILE, "backend", 39, 10)
        self.assertTrue(ok["feasible"])
        self.assertEqual(ok["estimated_weeks"], 39)

    def test_start_review_replan(self):
        g = start_goal(build_goal_plan(DEFAULT_PROFILE, "backend", 39, 10), date(2026, 1, 1))
        self.assertEqual(g["start_date"], "2026-01-01")
        first = review_goal(g, DEFAULT_PROFILE, {"checkins": []}, date(2026, 1, 1))
        self.assertEqual(first["status"], "刚启动")
        later = review_goal(g, DEFAULT_PROFILE, {"checkins": []}, date(2026, 3, 1))
        self.assertEqual(later["status"], "落后")
        ng, msg = replan_goal(g, DEFAULT_PROFILE, date(2026, 3, 1))
        self.assertGreater(ng["weekly_hours"], g["weekly_hours"])
        self.assertEqual(ng["version"], 2)
        self.assertIn("重新规划", msg)


if __name__ == "__main__":
    unittest.main()
