# -*- coding: utf-8 -*-
"""已修复问题的回归测试集。"""
import copy
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass import account, advisor, agent_loop, auth, database, goal_agent, report_export
from compass.data import courses_for_direction, load_courses
from compass.state import DEFAULT_PROFILE


class TestRegressions(unittest.TestCase):
    def test_replan_preserves_progress_and_updates_plan_rows_and_weeks(self):
        draft = goal_agent.build_goal_plan(DEFAULT_PROFILE, "backend", 30, 10)
        goal = goal_agent.start_goal(draft, today=date(2026, 1, 1))
        first_name = draft["plan_rows"][0]["course"]
        cid1 = next(c["id"] for c in load_courses() if c["name"] == first_name)
        p2 = dict(DEFAULT_PROFILE, learned_courses=list(DEFAULT_PROFILE["learned_courses"]) + [cid1])

        rev_before = goal_agent.review_goal(goal, p2, {"checkins": []}, today=date(2026, 3, 15))
        new_goal, _ = goal_agent.replan_goal(goal, p2, today=date(2026, 3, 15))
        rev_after = goal_agent.review_goal(new_goal, p2, {"checkins": []}, today=date(2026, 3, 15))

        self.assertGreater(rev_before["progress_pct"], 0)
        self.assertEqual(rev_after["progress_pct"], rev_before["progress_pct"])
        self.assertEqual(rev_after["completed_hours"], rev_before["completed_hours"])
        self.assertEqual(new_goal["plan_rows"], new_goal["plan_snapshot"])
        self.assertEqual(new_goal["plan_rows"][0]["week_start"], rev_after["current_week"])
        self.assertIn(new_goal["plan_rows"][0]["course"], rev_after["current_courses"])

    def test_advisor_weekly_plan_no_duplicate_summary(self):
        r = advisor.answer_question("这周怎么安排？", DEFAULT_PROFILE, use_llm=False)
        self.assertEqual(r["answer"].count("按这个节奏"), 1)

        all_done = dict(DEFAULT_PROFILE, learned_courses=[c["id"] for c in courses_for_direction("backend")])
        r_done = advisor.answer_question("后端开发这周怎么安排？", all_done, use_llm=False)
        self.assertIn("已经标记为已学", r_done["answer"])

    def test_advisor_skill_word_boundaries_and_graduate_majors(self):
        p = copy.deepcopy(DEFAULT_PROFILE)
        p["skills"] = []
        r = advisor.answer_question("我会 JavaScript 和 Django", p, use_llm=False)
        self.assertIn("JavaScript", r["profile"]["skills"])
        self.assertNotIn("Java", r["profile"]["skills"])
        self.assertNotIn("Go", r["profile"]["skills"])

        r_go = advisor.answer_question("我会Go语言和Java", p, use_llm=False)
        self.assertIn("Go", r_go["profile"]["skills"])
        self.assertIn("Java", r_go["profile"]["skills"])

        r_grad = advisor.answer_question("我专业是电子信息", p, use_llm=False)
        self.assertTrue(any("电子信息" in c for c in r_grad["changes"]))

    def test_advisor_llm_prompt_includes_memory_and_feedback(self):
        msgs = advisor._build_llm_messages(
            "我该先学什么？",
            DEFAULT_PROFILE,
            "参考回答",
            memory_text="喜欢先看视频",
            feedback_hint="请更具体",
        )
        self.assertIn("喜欢先看视频", msgs[0]["content"])
        self.assertIn("请更具体", msgs[0]["content"])

        captured = {}

        def fake_glm(question, profile, local_answer, history=None, memory_text=None, feedback_hint=None):
            captured["memory_text"] = memory_text
            captured["feedback_hint"] = feedback_hint
            return "润色后的回答"

        with patch.object(advisor, "get_glm_api_key", return_value="sk-test"), \
             patch.object(advisor, "_glm_answer", side_effect=fake_glm):
            advisor.answer_question(
                "我该先学什么？",
                DEFAULT_PROFILE,
                use_llm=True,
                memory_text="晚上学习",
                feedback_hint="别太笼统",
            )
        self.assertEqual(captured, {"memory_text": "晚上学习", "feedback_hint": "别太笼统"})

    def test_get_app_setting_does_not_cache_transient_db_error(self):
        database.clear_app_setting_cache()
        calls = {"n": 0}

        class FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, *a, **kw):
                class Cur:
                    def fetchone(self_inner):
                        return ("sk-recovered",)

                return Cur()

        def flaky_conn():
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("transient neon wake timeout")
            return FakeConn()

        with patch.object(database, "is_database_configured", return_value=True), \
             patch.object(database, "ensure_schema", return_value=None), \
             patch.object(database, "get_connection", side_effect=flaky_conn):
            self.assertIsNone(database.get_app_setting("glm_api_key"))
            self.assertEqual(database.get_app_setting("glm_api_key"), "sk-recovered")
        database.clear_app_setting_cache()

    def test_admin_string_user_id_safe_in_account_functions(self):
        with patch.object(account, "is_database_configured", return_value=True), \
             patch.object(auth, "is_database_configured", return_value=True):
            self.assertEqual(account.export_user_data("admin"), {})
            ok_del, msg_del = account.delete_user_account("admin")
            self.assertFalse(ok_del)
            self.assertIn("管理员", msg_del)
            ok_pwd, msg_pwd = account.change_user_password("admin", "old1234567", "new1234567")
            self.assertFalse(ok_pwd)
            self.assertIn("环境变量", msg_pwd)

    def test_parse_report_blocks_keeps_rows_with_dash_cell(self):
        md = "| 课程 | 备注 |\n|---|---|\n| Python | - |\n| SQL | 良好 |\n"
        blocks = report_export.parse_report_blocks(md)
        self.assertEqual(blocks, [("table", [["课程", "备注"], ["Python", "-"], ["SQL", "良好"]])])

    def test_agent_loop_gates_evaluate_goal_and_cross_major_llm_parse(self):
        seen_allowed = []

        def fake_decide(goal_text, parsed, observations, allowed):
            seen_allowed.append(list(allowed))
            return None

        with patch.object(agent_loop, "get_glm_api_key", return_value="sk-test"), \
             patch.object(agent_loop, "parse_goal_text_llm", return_value=None), \
             patch.object(agent_loop, "_llm_decide_next", side_effect=fake_decide):
            run = agent_loop.run_goal_agent("我想8周后投后端岗", DEFAULT_PROFILE, use_llm=True)
        self.assertEqual(run["status"], "completed")
        self.assertNotIn("evaluate_goal", seen_allowed[0])

        captured_prompt = {}

        def fake_glm_json(prompt, max_tokens=400):
            captured_prompt["prompt"] = prompt
            return {"direction_id": "litigation", "target_weeks": 104, "weekly_hours": 10}

        with patch.object(agent_loop, "get_glm_api_key", return_value="sk-test"), \
             patch.object(agent_loop, "_glm_json", side_effect=fake_glm_json):
            out = agent_loop.parse_goal_text_llm("2年内当律师，每周10小时", DEFAULT_PROFILE)
        self.assertIn("litigation=", captured_prompt["prompt"])
        self.assertEqual(out["direction_id"], "litigation")

    def test_flow_guide_uses_existing_page_paths_and_no_raw_anchor(self):
        from compass import ui

        html_out = ui.flow_guide_html()
        self.assertNotIn("<a ", html_out)
        steps, _ = ui._flow_guide_state()
        for _, rel_path, _ in steps:
            self.assertTrue((ROOT / rel_path).is_file(), f"Missing page path: {rel_path}")


if __name__ == "__main__":
    unittest.main()
