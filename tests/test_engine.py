# -*- coding: utf-8 -*-
"""Career Compass 核心引擎的轻量单元测试。"""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from compass.data import (course_by_id, load_courses, load_directions, load_graduate_catalog, load_major_catalog,
                           load_major_options, load_majors, load_occupation_catalog, major_by_id)
from compass.engine import WEIGHTS, build_learning_plan, recommend_directions
from compass.report import generate_report
from compass.report_export import build_docx_report, build_pdf_report
from compass.state import DEFAULT_PROFILE


class TestCareerCompassData(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(load_majors()), 40)
        self.assertEqual(len(load_directions()), 325)
        self.assertEqual(len(load_courses()), 1725)
        self.assertGreaterEqual(min(Counter(d["category"] for d in load_directions()).values()), 3)

    def test_no_salary_data(self):
        # 薪资没有可靠公开统一来源，整库不提供 salary_range / 参考月薪。
        self.assertTrue(all("salary_range" not in d for d in load_directions()))
        self.assertTrue(all("参考月薪" not in json.dumps(c, ensure_ascii=False) for c in load_courses()))

    def test_official_catalogs(self):
        majors = load_major_catalog()
        self.assertEqual(len(majors), 845)
        self.assertEqual(len({m["discipline"] for m in majors}), 12)
        self.assertEqual(len({m["major_class"] for m in majors}), 93)
        self.assertEqual(sum(1 for m in majors if m.get("detailed")), 40)
        self.assertTrue(all(m.get("direction_fit") for m in majors))
        occupations = load_occupation_catalog()
        self.assertEqual(len(occupations), 1639)
        self.assertEqual(len({o["group_code"] for o in occupations}), 8)

    def test_graduate_catalog(self):
        grad = load_graduate_catalog()
        self.assertEqual(len(grad), 181)
        self.assertEqual(len({m["discipline"] for m in grad}), 14)
        self.assertEqual(sum(1 for m in grad if m["degree_type"] == "学术学位"), 120)
        self.assertEqual(sum(1 for m in grad if m["degree_type"] == "专业学位"), 61)
        self.assertEqual(sum(1 for m in grad if m["only_master"]), 31)
        self.assertTrue(all(m["degree"] == "硕士" and m["id"].startswith("grad_") for m in grad))
        self.assertTrue(all(m["direction_fit"] for m in grad))
        self.assertEqual(len(load_major_options()), 1026)
        self.assertEqual(major_by_id("grad_0101")["name"], "哲学")

    def test_every_direction_has_all_stages(self):
        for d in load_directions():
            stages = {c["stage"] for c in load_courses() if d["id"] in c["directions"]}
            self.assertEqual(stages, {1, 2, 3, 4}, d["id"])

    def test_every_direction_skill_is_reachable(self):
        course_skills = {s for c in load_courses() for s in c["skills"]}
        for d in load_directions():
            self.assertTrue(set(d["core_skills"]) <= course_skills, d["id"])

    def test_direction_data_quality(self):
        dirs = load_directions()
        self.assertEqual(len({d["id"] for d in dirs}), 325)
        self.assertEqual(len({d["name"] for d in dirs}), 325)
        self.assertEqual(sum(1 for d in dirs[-125:] if d.get("layer") == "细分岗位"), 125)
        self.assertEqual(len({frozenset(d["core_skills"]) for d in dirs}), 325)
        last = {d["id"] for d in dirs[-125:]}
        self.assertLessEqual(sum(1 for x in recommend_directions(DEFAULT_PROFILE)[:20] if x["id"] in last), 12)

    def test_course_content_status(self):
        counts = Counter(c.get("content_status") for c in load_courses())
        self.assertEqual(counts["full"], 181)
        self.assertEqual(counts["summary_only"], 260)
        self.assertEqual(counts["placeholder"], 1284)
        self.assertEqual(len({d for c in load_courses() if c.get("content_status") == "full" for d in c.get("directions", [])}), 78)
        self.assertTrue(all(c.get("brief") for c in load_courses()))
        avg_brief = sum(len(c["brief"]) for c in load_courses()) / len(load_courses())
        self.assertGreaterEqual(avg_brief, 275)
        self.assertLessEqual(avg_brief, 295)
        for c in load_courses():
            self.assertIn(c.get("content_status"), ("full", "summary_only", "placeholder"))
            if c["content_status"] == "full":
                pack = c["learning_pack"]
                self.assertTrue(pack["objective"])
                self.assertGreaterEqual(len(pack["key_content"]), 3)
                self.assertTrue(all(k["topic"] and k["content"] for k in pack["key_content"]))
                self.assertTrue(pack["search_keywords"])
                self.assertGreaterEqual(len(pack["outline"]), 3)
                self.assertTrue(pack["practice"])
                self.assertTrue(pack["assessment"])
                self.assertIsInstance(pack.get("resources", []), list)


class TestCareerCompassEngine(unittest.TestCase):
    def test_weights_sum_to_one(self):
        self.assertEqual(WEIGHTS, {"major": 0.30, "knowledge": 0.30, "education": 0.30, "interest": 0.10})
        self.assertAlmostEqual(sum(WEIGHTS.values()), 1.0)

    def test_default_profile_recommends_backend_first(self):
        rs = recommend_directions(DEFAULT_PROFILE)
        self.assertEqual(rs[0]["id"], "backend")
        self.assertEqual([r["total_score"] for r in rs], sorted([r["total_score"] for r in rs], reverse=True))

    def test_skill_only_profile_and_cross_major_hot_roles(self):
        # 仅通过简历/技能填写、未手动勾选课程时，知识分不再被腰斩
        agent_prof = {
            "education": "本科",
            "major_id": "se",
            "learned_courses": [],
            "skills": ["Python", "TypeScript", "Docker", "SQL", "LLM 应用", "RAG", "Agent", "Prompt Engineering"],
            "interests": ["人工智能", "技术研发"],
            "weekly_hours": 15,
        }
        top3_ids = [r["id"] for r in recommend_directions(agent_prof)[:3]]
        self.assertIn("agent_engineer", top3_ids)
        self.assertIn("fullstack_dev", top3_ids)

        # 修复后的交叉热门方向映射：ai / cs 不再漏配自动驾驶与大模型基建
        ai_m = major_by_id("ai")
        cs_m = major_by_id("cs")
        self.assertGreaterEqual(ai_m["direction_fit"].get("autonomous_driving", 0), 80)
        self.assertGreaterEqual(ai_m["direction_fit"].get("llm_infra", 0), 80)
        self.assertGreaterEqual(cs_m["direction_fit"].get("autonomous_driving", 0), 80)
        self.assertGreaterEqual(cs_m["direction_fit"].get("harmonyos_dev", 0), 80)

    def test_target_directions_boost_and_summary(self):
        from compass.engine import summary_line

        prof = dict(DEFAULT_PROFILE, target_directions=["agent_engineer"])
        recs = recommend_directions(prof)
        ag = next(r for r in recs if r["id"] == "agent_engineer")
        base_ag = next(r for r in recommend_directions(DEFAULT_PROFILE) if r["id"] == "agent_engineer")
        self.assertTrue(ag["is_target"])
        self.assertGreater(ag["total_score"], base_ag["total_score"])
        self.assertTrue(any("期望岗位" in x for x in ag["reasons"]))
        self.assertIn("智能体开发工程师", summary_line(prof))

    def test_score_is_explainable(self):
        top = recommend_directions(DEFAULT_PROFILE)[0]
        self.assertTrue(top["reasons"])
        self.assertGreater(top["total_score"], 0)
        self.assertTrue(top["core_skills"])

    def test_learning_plan_is_sequential(self):
        plan = build_learning_plan(DEFAULT_PROFILE, "backend")
        self.assertGreater(plan["pending_count"], 0)
        prev = 0
        for row in plan["rows"]:
            self.assertGreater(row["week_start"], prev)
            prev = row["week_end"]

    def test_learning_plan_respects_prerequisites(self):
        for direction_id in ("backend", "llm_app", "cybersecurity", "ai_product"):
            plan = build_learning_plan(DEFAULT_PROFILE, direction_id)
            seen = set(DEFAULT_PROFILE["learned_courses"])
            for row in plan["rows"]:
                c = course_by_id(row["course_id"])
                for p in c.get("prereq", []):
                    self.assertIn(p, seen, f"{direction_id}: {c['name']} 未满足先修 {p}")
                seen.add(c["id"])


class TestReportExport(unittest.TestCase):
    def test_word_and_pdf_exports(self):
        report = generate_report(DEFAULT_PROFILE)
        docx_bytes = build_docx_report(report)
        pdf_bytes = build_pdf_report(report)
        self.assertTrue(docx_bytes.startswith(b"PK"))
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(docx_bytes), 10000)
        self.assertGreater(len(pdf_bytes), 5000)


if __name__ == "__main__":
    unittest.main()
