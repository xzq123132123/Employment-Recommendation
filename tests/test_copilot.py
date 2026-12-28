# -*- coding: utf-8 -*-
"""自主规划智能体（compass.copilot）单元测试：含 GLM ReAct 循环、JD 缺口分析与全量 CRUD 工具。"""
import copy
import json
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass.copilot import COPILOT_TOOL_SPECS, build_proactive_greeting, run_copilot_turn
from compass.goal_agent import build_goal_plan, start_goal
from compass.state import DEFAULT_PROFILE


class TestCopilot(unittest.TestCase):
    def test_proactive_greeting_adapts_to_state(self):
        g_default = build_proactive_greeting(DEFAULT_PROFILE, None, {"checkins": []})
        self.assertIn("自主规划智能体", g_default["message"])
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
        self.assertIn("create_goal_draft", tool_names)
        self.assertIn("goal_draft", [c["type"] for c in turn["cards"]])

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

    def test_jd_gap_analysis_and_catalog_search_and_remove_skill(self):
        jd = "岗位职责与任职要求：招聘后端开发实习生，熟悉 Java、Spring Boot、SQL、Redis、Docker、Linux、Git，本科及以上学历。"
        turn_jd = run_copilot_turn(jd, profile=DEFAULT_PROFILE)
        self.assertEqual(turn_jd["steps"][0]["tool"], "analyze_jd_gap")
        jd_card = next(c for c in turn_jd["cards"] if c["type"] == "jd_gap")
        self.assertIn("SQL", jd_card["matched_skills"])
        self.assertTrue(len(jd_card["missing_skills"]) >= 2)
        self.assertTrue(len(jd_card["courses"]) >= 1)

        turn_search = run_copilot_turn("在课程库里帮我搜一下跟 RAG 相关的课", profile=DEFAULT_PROFILE)
        self.assertEqual(turn_search["steps"][0]["tool"], "search_course_catalog")
        self.assertIn("RAG", turn_search["answer"])

        turn_del = run_copilot_turn("把画像里的 SQL 技能删掉", profile=DEFAULT_PROFILE)
        self.assertTrue(turn_del["profile_changed"])
        self.assertNotIn("SQL", turn_del["profile"]["skills"])

    def test_goal_lifecycle_requires_human_confirmation(self):
        goal = start_goal(build_goal_plan(DEFAULT_PROFILE, "backend", 20, 15), today=date(2026, 1, 1))
        turn = run_copilot_turn("帮我放弃目标", profile=DEFAULT_PROFILE, goal=goal)
        self.assertFalse(turn["goal_changed"])  # 不静默删除，需卡片确认
        confirm = next(c for c in turn["cards"] if c["type"] == "goal_action_confirm")
        self.assertEqual(confirm["action"], "abandon")

    def test_glm_react_multi_step_tool_chain_and_fallback(self):
        self.assertGreaterEqual(len(COPILOT_TOOL_SPECS), 10)
        call_idx = {"n": 0}
        live_steps = []

        def fake_llm(messages, tools):
            call_idx["n"] += 1
            if call_idx["n"] == 1:
                return {
                    "choices": [{
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {"id": "tc1", "type": "function", "function": {"name": "update_profile", "arguments": json.dumps({"remove_skills": ["SQL"]})}},
                                {"id": "tc2", "type": "function", "function": {"name": "compare_directions", "arguments": json.dumps({"direction_names": ["前端开发", "数据分析"]})}},
                            ],
                        }
                    }]
                }
            if call_idx["n"] == 2:
                return {
                    "choices": [{
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {"id": "tc3", "type": "function", "function": {"name": "create_goal_draft", "arguments": json.dumps({"direction_name": "数据分析", "target_weeks": 10, "weekly_hours": 12})}},
                            ],
                        }
                    }]
                }
            return {
                "choices": [{
                    "message": {
                        "role": "assistant",
                        "content": "已移除 SQL 技能、对比前端与数据分析，并为更快上手的数据分析生成了 10 周计划草稿。",
                    }
                }]
            }

        turn = run_copilot_turn(
            "把我技能里的 SQL 删掉，对比前端和数据分析哪个更容易学完，给容易的那个排 10 周计划",
            profile=DEFAULT_PROFILE,
            use_llm=True,
            llm_caller=fake_llm,
            on_step=lambda s: live_steps.append(s["tool"]),
        )
        self.assertEqual(turn["decision_source"], "glm_react")
        self.assertNotIn("SQL", turn["profile"]["skills"])
        self.assertEqual([s["tool"] for s in turn["steps"]], ["update_profile", "compare_directions", "create_goal_draft"])
        self.assertEqual(live_steps, ["update_profile", "compare_directions", "create_goal_draft"])
        self.assertIn("goal_draft", [c["type"] for c in turn["cards"]])

        # 当 LLM 抛错时自动降级到规则路由，不崩溃
        def broken_llm(messages, tools):
            raise RuntimeError("mock network error")

        fb = run_copilot_turn("帮我导出报告", profile=DEFAULT_PROFILE, use_llm=True, llm_caller=broken_llm)
        self.assertEqual(fb["decision_source"], "rule")
        self.assertIn("export_report", [c["type"] for c in fb["cards"]])

    def test_mock_interview_multi_turn_and_artifact(self):
        t1 = run_copilot_turn("按后端开发给我开一场模拟面试", profile=DEFAULT_PROFILE)
        self.assertEqual(t1["steps"][0]["tool"], "start_mock_interview")
        self.assertEqual(t1["artifact"]["type"], "mock_interview")
        iv = t1["interview_state"]
        self.assertTrue(iv["active"])
        self.assertEqual(len(iv["questions"]), 3)

        # 连续作答 3 题直到结束
        for ans in (
            "我觉得可以用哈希表和布隆过滤器兜底缓存穿透，再加互斥锁防止击穿，随机 TTL 避免雪崩。",
            "使用 EXPLAIN 查看执行计划、关注最左前缀和覆盖索引避免回表。",
            "我在课程项目里负责接口设计与压测调优，把慢查询从 800ms 优化到了 80ms。",
        ):
            t_next = run_copilot_turn(ans, profile=DEFAULT_PROFILE, interview_state=iv)
            self.assertEqual(t_next["steps"][0]["tool"], "evaluate_interview_answer")
            iv = t_next["interview_state"]
        self.assertFalse(iv["active"])
        self.assertEqual(len(iv["evaluations"]), 3)
        self.assertIsNotNone(iv["avg_score"])
        self.assertTrue(len(t_next["next_actions"]) >= 2)

    def test_skill_quiz_and_resume_star_artifacts(self):
        t_quiz = run_copilot_turn("给我出 Docker 随堂小测", profile=DEFAULT_PROFILE)
        self.assertEqual(t_quiz["steps"][0]["tool"], "start_skill_quiz")
        self.assertEqual(t_quiz["artifact"]["type"], "skill_quiz")
        self.assertEqual(len(t_quiz["artifact"]["items"]), 3)

        t_res = run_copilot_turn("帮我用 STAR 法则改写简历：用 Python 和 SQL 做了成绩管理系统", profile=DEFAULT_PROFILE)
        self.assertEqual(t_res["steps"][0]["tool"], "optimize_resume_bullets")
        self.assertEqual(t_res["artifact"]["type"], "resume_star")
        self.assertGreaterEqual(len(t_res["artifact"]["bullets"]), 3)
        self.assertTrue(len(t_res["next_actions"]) >= 2)


if __name__ == "__main__":
    unittest.main()
