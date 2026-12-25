# -*- coding: utf-8 -*-
"""目标学习 Agent 的评估集、澄清、记忆与主动提醒测试。"""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass.agent_eval import run_agent_evaluation
from compass.agent_loop import (build_clarification_questions, build_goal_nudges, parse_goal_text,
                                  run_goal_agent, summarize_agent_memory)
from compass.goal_agent import build_goal_plan, start_goal
from compass.state import DEFAULT_PROFILE


class TestAgentEvalSet(unittest.TestCase):
    def test_eval_set_24_cases_all_pass(self):
        res = run_agent_evaluation()
        self.assertEqual(res["total"], 24)
        self.assertEqual(res["passed"], 24)
        for key in ("direction", "weeks", "hours", "steps"):
            self.assertEqual(res["metrics"][key], 1.0)


class TestAgentClarificationAndMemory(unittest.TestCase):
    def test_clarification_questions_for_missing_fields(self):
        p = parse_goal_text("我想学前端", DEFAULT_PROFILE)
        qs = build_clarification_questions(p)
        self.assertTrue(any("多少周" in q for q in qs))
        self.assertTrue(any("多少小时" in q for q in qs))

    def test_memory_reuses_last_direction_for_vague_goal(self):
        mem = [{"goal_text": "我想8周后能投后端岗，每周15小时",
                "parsed": {"direction_id": "backend", "direction_name": "后端开发"},
                "status": "completed", "evaluation": {"passed": True}}]
        s = summarize_agent_memory(mem)
        self.assertEqual(s["last_direction_id"], "backend")
        run = run_goal_agent("帮我重新排一次计划", DEFAULT_PROFILE, use_llm=False, memory_runs=mem)
        self.assertEqual(run["parsed"]["direction_id"], "backend")
        self.assertEqual(run["memory_used"]["count"], 1)


class TestAgentNudges(unittest.TestCase):
    def test_behind_and_idle_nudges(self):
        g = start_goal(build_goal_plan(DEFAULT_PROFILE, "backend", 39, 10), date(2026, 1, 1))
        ns = build_goal_nudges(g, DEFAULT_PROFILE, {"checkins": []}, date(2026, 3, 1))
        kinds = [n["kind"] for n in ns]
        self.assertIn("behind", kinds)
        self.assertIn("idle", kinds)

    def test_deadline_week_review(self):
        g = start_goal(build_goal_plan(DEFAULT_PROFILE, "backend", 1, 10), date(2026, 1, 1))
        ns = build_goal_nudges(g, DEFAULT_PROFILE, {"checkins": []}, date(2026, 1, 5))
        self.assertIn("deadline", [n["kind"] for n in ns])

    def test_no_goal_no_nudge(self):
        self.assertEqual(build_goal_nudges(None, DEFAULT_PROFILE, {"checkins": []}), [])


if __name__ == "__main__":
    unittest.main()
