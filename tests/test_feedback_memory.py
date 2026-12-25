# -*- coding: utf-8 -*-
"""反馈学习 / 长期偏好记忆的轻量测试。"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass.advisor import answer_question
from compass.feedback import build_feedback_guidance, summarize_feedback
from compass.state import DEFAULT_PROFILE
from compass.user_memory import extract_preferences


class TestFeedbackMemory(unittest.TestCase):
    def test_extract_preferences(self):
        prefs = extract_preferences("我喜欢先看视频再动手，我不喜欢纯理论")
        self.assertIn("喜欢先看视频再动手", prefs)
        self.assertIn("不喜欢纯理论", prefs)
        self.assertEqual(extract_preferences("我学过 Python"), [])

    def test_feedback_summary_and_guidance(self):
        rows = [{"rating": -1, "reason": "太笼统"}, {"rating": -1, "reason": "太笼统"}, {"rating": 1, "reason": ""}]
        s = summarize_feedback(rows)
        self.assertEqual(s["total"], 3)
        self.assertEqual(s["down"], 2)
        hint = build_feedback_guidance(rows)
        self.assertIn("太笼统", hint)
        self.assertIn("更具体", hint)

    def test_answer_question_uses_memory_feedback_text(self):
        r = answer_question("我该先学什么？", DEFAULT_PROFILE, use_llm=False,
                             memory_text="喜欢先看视频", feedback_hint="更具体")
        self.assertIn("长期记忆", r["answer"])
        self.assertIn("反馈", r["answer"])


if __name__ == "__main__":
    unittest.main()
