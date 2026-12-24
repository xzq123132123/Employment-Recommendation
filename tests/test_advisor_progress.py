# -*- coding: utf-8 -*-
"""AI 学习顾问 / 学习打卡的轻量单元测试。"""
import copy
import unittest
from datetime import date, timedelta
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass.advisor import answer_question
from compass.auth import hash_password, validate_username, verify_password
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
        self.assertIn("c001", data["completed_courses"])
        self.assertEqual(len(progress_mod.load_progress()["checkins"]), 1)


class TestAuth(unittest.TestCase):
    def test_password_hash_roundtrip(self):
        stored = hash_password("correct-horse")
        self.assertTrue(verify_password("correct-horse", stored))
        self.assertFalse(verify_password("wrong", stored))
        self.assertNotIn("correct-horse", stored)

    def test_username_validation(self):
        self.assertIsNone(validate_username("小明"))
        self.assertIsNotNone(validate_username("a"))


if __name__ == "__main__":
    unittest.main()
