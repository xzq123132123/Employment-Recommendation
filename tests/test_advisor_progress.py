# -*- coding: utf-8 -*-
"""AI 学习顾问 / 学习打卡的轻量单元测试。"""
import copy
import unittest
from datetime import date, timedelta
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass.advisor import MAX_CONTEXT_TURNS, _build_llm_messages, _recent_history, answer_question
from compass.auth import hash_password, register_user, validate_username, verify_password
from compass import progress as progress_mod
from compass.state import DEFAULT_PROFILE


class TestAdvisor(unittest.TestCase):
    def test_question_uses_profile(self):
        r = answer_question("我该先学什么？", DEFAULT_PROFILE)
        self.assertIn("推荐", r["answer"])
        self.assertIn("先学", r["answer"])

    def test_learn_update_skill(self):
        p = copy.deepcopy(DEFAULT_PROFILE)
        p["skills"] = []
        r = answer_question("我学过 Python", p)
        self.assertTrue(r["changes"])
        self.assertIn("Python", r["profile"]["skills"])

    def test_compare_directions(self):
        r = answer_question("后端开发和大模型应用开发哪个更适合我？", DEFAULT_PROFILE)
        self.assertIn("后端开发", r["answer"])
        self.assertIn("大模型应用开发", r["answer"])

    def test_salary_question_does_not_fabricate_numbers(self):
        r = answer_question("这个方向薪资怎么样？", DEFAULT_PROFILE, use_llm=False)
        self.assertIn("不提供薪资数据", r["answer"])
        self.assertNotIn("参考月薪", r["answer"])

    def test_context_history_capped_to_10_turns(self):
        self.assertEqual(MAX_CONTEXT_TURNS, 10)
        long_history = [{"role": "assistant", "content": "欢迎语"}]
        for i in range(15):
            long_history.append({"role": "user", "content": f"问题{i}"})
            long_history.append({"role": "assistant", "content": f"回答{i}"})
        trimmed = _recent_history(long_history)
        self.assertEqual(len(trimmed), 20)
        self.assertEqual(trimmed[0]["content"], "问题5")
        self.assertEqual(trimmed[-1]["content"], "回答14")

        msgs = _build_llm_messages("最新问题", DEFAULT_PROFILE, "参考回答", history=long_history)
        # 1 system + 20 history (10 turns) + 1 current user = 22
        self.assertEqual(len(msgs), 22)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[-1], {"role": "user", "content": "最新问题"})

    def test_local_followup_remembers_direction(self):
        history = [
            {"role": "user", "content": "大模型应用开发前景怎么样？"},
            {"role": "assistant", "content": "大模型应用开发前景不错。"},
        ]
        r = answer_question("那它还缺哪些技能？", DEFAULT_PROFILE, use_llm=False, history=history)
        self.assertIn("大模型应用开发", r["answer"])


class TestProgress(unittest.TestCase):
    def test_streak(self):
        d = date.today()
        data = {"checkins": [
            {"date": d.isoformat(), "minutes": 30},
            {"date": (d - timedelta(days=1)).isoformat(), "minutes": 20},
            {"date": (d - timedelta(days=2)).isoformat(), "minutes": 10},
        ], "completed_courses": []}
        s = progress_mod.get_stats(data)
        self.assertEqual(s["streak"], 3)
        self.assertEqual(s["total_minutes"], 60)

    def test_record_checkin(self):
        progress_mod.reset_progress()
        data = progress_mod.record_checkin("c001", minutes=25, note="test")
        self.assertEqual(len(data["checkins"]), 1)
        self.assertNotIn("c001", data["completed_courses"])
        self.assertEqual(len(progress_mod.load_progress()["checkins"]), 1)
        done_data = progress_mod.record_completion("c001")
        self.assertIn("c001", done_data["completed_courses"])


class TestAuth(unittest.TestCase):
    def test_password_hash_roundtrip(self):
        stored = hash_password("correct-horse")
        self.assertTrue(verify_password("correct-horse", stored))
        self.assertFalse(verify_password("wrong", stored))
        self.assertNotIn("correct-horse", stored)

    def test_username_validation(self):
        self.assertIsNone(validate_username("abcdefghij"))
        self.assertIsNone(validate_username("abcdefghijklmno"))
        self.assertIsNotNone(validate_username("abcdefghi"))
        self.assertIsNotNone(validate_username("abcdefghijklmnop"))

    def test_password_length(self):
        ok, msg = register_user("abcdefghij", "short")
        self.assertFalse(ok)
        self.assertIn("10–15", msg)


if __name__ == "__main__":
    unittest.main()
