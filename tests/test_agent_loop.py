# -*- coding: utf-8 -*-
"""目标学习 Agent 的解析、工具循环、自动复盘与效果评估测试。"""
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass.advisor import _course_detail_answer, _find_course, answer_question
from compass.agent_loop import AGENT_MAX_STEPS, ToolRegistry, evaluate_goal_health, parse_goal_text, run_goal_agent
from compass import database
from compass.goal_agent import auto_review_after_checkin, build_goal_plan, start_goal
from compass.state import DEFAULT_PROFILE


class TestGoalParsing(unittest.TestCase):
    def test_parse_full_sentence(self):
        p = parse_goal_text("我想8周后能投后端岗，每周15小时", DEFAULT_PROFILE)
        self.assertEqual(p["direction_id"], "backend")
        self.assertEqual(p["target_weeks"], 8)
        self.assertEqual(p["weekly_hours"], 15)
        self.assertTrue(p["direction_auto"])
        self.assertEqual(p["assumptions"], [])

    def test_parse_months_and_daily_hours(self):
        p = parse_goal_text("3个月转行数据分析，每天1小时", DEFAULT_PROFILE)
        self.assertEqual(p["direction_id"], "data_analysis")
        self.assertEqual(p["target_weeks"], 13)
        self.assertEqual(p["weekly_hours"], 7)

    def test_parse_missing_fields_are_assumptions(self):
        p = parse_goal_text("我想学前端", DEFAULT_PROFILE)
        self.assertEqual(p["direction_id"], "frontend")
        self.assertEqual(p["target_weeks"], DEFAULT_PROFILE["target_weeks"])
        self.assertEqual(p["weekly_hours"], DEFAULT_PROFILE["weekly_hours"])
        self.assertGreaterEqual(len(p["assumptions"]), 2)


class TestCourseDetailAnswer(unittest.TestCase):
    def test_course_detail_uses_learning_pack(self):
        c = _find_course("请详细介绍《Python 程序设计》这门课")
        self.assertIsNotNone(c)
        self.assertEqual(c["id"], "c001")
        ans = _course_detail_answer(c)
        self.assertIn("核心知识点", ans)
        self.assertIn("变量与数据类型", ans)

    def test_course_detail_for_course_without_pack(self):
        from compass.data import load_courses
        c = next(x for x in load_courses() if x.get("content_status") == "placeholder")
        ans = answer_question("请详细介绍《" + c["name"] + "》这门课", DEFAULT_PROFILE, use_llm=False)["answer"]
        self.assertIn(c["name"], ans)
        self.assertIn(c["brief"], ans)


class TestGlmFastPath(unittest.TestCase):
    def test_secret_returns_without_db_roundtrip(self):
        # 页面加载时不应该为了“是否已配置 GLM”去连数据库：Secrets有 key 就直接返回。
        with patch.object(database, "get_app_setting", side_effect=AssertionError("DB call during page load")), \
             patch.object(database, "_secret", side_effect=lambda name: "sk-test" if name == "GLM_API_KEY" else None):
            self.assertEqual(database.get_glm_api_key(), "sk-test")


class TestAgentLoop(unittest.TestCase):
    def test_tool_loop_has_auditable_steps(self):
        run = run_goal_agent("我想8周后能投后端岗，每周15小时", DEFAULT_PROFILE, use_llm=False)
        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["decision_source"], "rule")
        self.assertEqual([s["tool"] for s in run["steps"]],
                         ["get_profile", "recommend_directions", "search_courses", "build_learning_plan", "evaluate_goal"])
        self.assertTrue(all(s["ok"] for s in run["steps"]))
        self.assertEqual(run["draft"]["direction_id"], "backend")
        self.assertEqual(run["draft"]["target_weeks"], 8)
        self.assertEqual(run["draft"]["weekly_hours"], 15)
        self.assertIn("passed", run["evaluation"])

    def test_max_steps_budget_is_enforced(self):
        run = run_goal_agent("我想学前端", DEFAULT_PROFILE, max_steps=2, use_llm=False)
        self.assertEqual(len(run["steps"]), 2)
        self.assertLessEqual(len(run["steps"]), AGENT_MAX_STEPS)

    def test_tool_registry_unknown_tool(self):
        with self.assertRaises(ValueError):
            ToolRegistry(DEFAULT_PROFILE).call("d_o_e_s_n_o_t_exist")


class TestAutoReview(unittest.TestCase):
    def test_checkin_triggers_auto_replan_when_behind(self):
        g = start_goal(build_goal_plan(DEFAULT_PROFILE, "backend", 39, 10), date(2026, 1, 1))
        out = auto_review_after_checkin(g, DEFAULT_PROFILE, {"checkins": []}, date(2026, 3, 1))
        self.assertTrue(out["replanned"])
        self.assertEqual(out["review"]["status"], "落后")
        self.assertGreater(out["goal"]["weekly_hours"], g["weekly_hours"])
        self.assertEqual(out["goal"]["last_review_status"], "落后")
        self.assertIn("自动复盘", out["message"])

    def test_fresh_goal_does_not_replan(self):
        g = start_goal(build_goal_plan(DEFAULT_PROFILE, "backend", 39, 10), date(2026, 1, 1))
        out = auto_review_after_checkin(g, DEFAULT_PROFILE, {"checkins": []}, date(2026, 1, 1))
        self.assertFalse(out["replanned"])
        self.assertEqual(out["review"]["status"], "刚启动")

    def test_goal_health_metrics(self):
        g = start_goal(build_goal_plan(DEFAULT_PROFILE, "backend", 39, 10), date(2026, 1, 1))
        h = evaluate_goal_health(g, DEFAULT_PROFILE, {"checkins": []}, date(2026, 1, 1))
        self.assertIn("completion_rate", h)
        self.assertIn("risk", h)
        self.assertIn("criteria", h)


if __name__ == "__main__":
    unittest.main()
