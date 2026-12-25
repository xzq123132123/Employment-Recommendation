# -*- coding: utf-8 -*-
"""目标学习 Agent 的离线评估集：24 条中英文/数字/中文数字/月天数等目标说法。"""
from __future__ import annotations

from collections import defaultdict

# (goal_text, expected_direction_id, expected_weeks, expected_weekly_hours)
CASES = [
    ("我想8周后能投后端岗，每周15小时", "backend", 8, 15),
    ("3个月转行数据分析，每天1小时", "data_analysis", 13, 7),
    ("零基础转行做AI产品经理，希望20周内完成，每周15小时", "ai_product", 20, 15),
    ("半年内拿下前端开发实习", "frontend", 26, 10),
    ("我想学网络安全，每周8小时", "cybersecurity", 12, 8),
    ("16周成为测试开发工程师，每周20小时", "test_dev", 16, 20),
    ("想学算法工程，一年内打好基础", "algorithm_eng", 52, 10),
    ("我想做数据分析师，10周学完", "data_analysis", 10, 10),
    ("想转产品经理，每周12小时", "product_manager", 12, 12),
    ("我要做人工智能训练师，4周每周6小时", "ai_trainer", 4, 6),
    ("想成为大模型算法工程师，6个月，每周20小时", "llm_algorithm", 26, 20),
    ("30天内学会Excel数据分析", "data_analysis", 5, 10),
    ("计划12周学完UI/UX设计，每天2小时", "ui_ux", 12, 14),
    ("2年内当律师，每周10小时", "litigation", 104, 10),
    ("2年内成为注册会计师，每周10小时", "accounting", 104, 10),
    ("半年转行新媒体运营，每天1小时", "new_media", 26, 7),
    ("我想做嵌入式开发，一年时间", "embedded", 52, 10),
    ("希望16周掌握工业机器人工程师，每周18小时", "industrial_robot_engineer", 16, 18),
    ("数学系想转金融科技，8周，每周25小时", "fintech", 8, 25),
    ("2个月学完Python数据分析，每周10小时", "data_analysis", 9, 10),
    ("想成为心理咨询师，每周6小时", "psych_counsel", 12, 6),
    ("明年想考公务员，每周10小时", "public_admin", 12, 10),
    ("用15周学会前端，每天2小时", "frontend", 15, 14),
    ("20周学好大模型应用开发", "llm_app", 20, 10),
]


def run_agent_evaluation(profile=None, use_llm: bool = False) -> dict:
    """跑评估集：方向、周数、每周小时三个字段的准确率 + 工具步骤成功率。"""
    if profile is None:
        from .state import DEFAULT_PROFILE as profile
    from .agent_loop import parse_goal_text, run_goal_agent

    rows = []
    for text, exp_dir, exp_weeks, exp_hours in CASES:
        p = parse_goal_text(text, profile)
        r = run_goal_agent(text, profile, use_llm=use_llm)
        checks = {
            "direction": p.get("direction_id") == exp_dir,
            "weeks": p.get("target_weeks") == exp_weeks,
            "hours": p.get("weekly_hours") == exp_hours,
            "steps": r.get("status") == "completed" and len(r.get("steps", [])) == 5
                     and all(s.get("ok") for s in r.get("steps", [])),
        }
        rows.append({"text": text, "expected": [exp_dir, exp_weeks, exp_hours],
                     "got": [p.get("direction_id"), p.get("target_weeks"), p.get("weekly_hours")], "checks": checks})
    metrics = {k: round(sum(1 for r in rows if r["checks"][k]) / len(rows), 3) for k in ("direction", "weeks", "hours", "steps")}
    return {"total": len(rows), "passed": sum(1 for r in rows if all(r["checks"].values())),
            "metrics": metrics, "failures": [r for r in rows if not all(r["checks"].values())], "rows": rows}


if __name__ == "__main__":
    res = run_agent_evaluation()
    print(res["metrics"], res["passed"], "/", res["total"])
    for f in res["failures"][:20]:
        print(f["text"], "->", f["got"], "expected", f["expected"], f["checks"])
