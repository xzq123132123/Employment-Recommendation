# -*- coding: utf-8 -*-
"""账号体验与报告增强的轻量测试。"""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass.goal_agent import build_goal_plan, start_goal
from compass.legal import PRIVACY_NOTICE, USER_AGREEMENT
from compass.report import generate_plan_only_report, generate_report
from compass.report_export import build_docx_report, build_pdf_report
from compass.state import DEFAULT_PROFILE


class TestAgentReportSections(unittest.TestCase):
    def setUp(self):
        self.goal = start_goal(build_goal_plan(DEFAULT_PROFILE, "backend", 16, 15), date.today())
        self.report = generate_report(DEFAULT_PROFILE, direction_id="backend", goal=self.goal,
                                      agent_runs=[], progress={"checkins": []})

    def test_report_contains_agent_sections(self):
        for text in ("目标学习 Agent 目标诊断", "阶段目标（Agent 拆解）", "复盘记录", "效果评估", "可行性诊断"):
            self.assertIn(text, self.report)

    def test_plan_only_report_and_docs(self):
        plan = generate_plan_only_report(DEFAULT_PROFILE, "backend", goal=self.goal, progress={"checkins": []})
        self.assertIn("当前学习计划", plan)
        self.assertIn("阶段目标", plan)
        self.assertNotIn("我的画像", plan)
        self.assertTrue(build_docx_report(plan).startswith(b"PK"))
        self.assertTrue(build_pdf_report(plan).startswith(b"%PDF-"))


class TestLegalTexts(unittest.TestCase):
    def test_terms_and_privacy_available(self):
        self.assertIn("用户协议", USER_AGREEMENT)
        self.assertIn("隐私说明", PRIVACY_NOTICE)
        self.assertIn("删除账号", PRIVACY_NOTICE)


if __name__ == "__main__":
    unittest.main()
