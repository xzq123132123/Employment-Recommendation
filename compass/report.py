# -*- coding: utf-8 -*-
"""Career Compass 报告生成：个人职业与学习规划（Markdown）。"""
from __future__ import annotations

from datetime import datetime

from .data import course_by_id
from .engine import (
    STAGE_META,
    build_learning_plan,
    match_level,
    recommend_directions,
    roadmap_by_stage,
)


def generate_report(profile: dict, top_n: int = 5) -> str:
    recs = recommend_directions(profile)
    top = recs[0] if recs else None
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    major_name = profile.get("major_name") or _major_name(profile.get("major_id", ""))
    course_names = "、".join(_course_name(cid) for cid in profile.get("learned_courses", [])) or "暂无"

    lines = [
        "# Career Compass 个人职业与学习规划报告",
        "",
        f"> 生成时间：{now}",
        "",
        "---",
        "",
        "## 一、我的画像",
        "",
        f"- **最高学历**：{profile.get('education', '未填')}",
        f"- **专业**：{major_name}",
        f"- **已学课程**：{course_names}",
        f"- **自评技能**：{'、'.join(profile.get('skills', [])) or '暂无'}",
        f"- **兴趣方向**：{'、'.join(profile.get('interests', [])) or '还未确定'}",
        f"- **每周可投入**：{profile.get('weekly_hours', 10)} 小时",
        f"- **目标周期**：{profile.get('target_weeks', 12)} 周",
        "",
        "## 二、推荐结果总览",
        "",
        "| 排名 | 就业方向 | 综合匹配度 | 推荐等级 |",
        "|------|----------|-----------|----------|",
    ]
    for r in recs[:top_n]:
        lines.append(f"| {r['rank']} | {r['icon']} {r['name']} | {r['total_score']:.1f}% | {match_level(r['total_score'])} |")
    lines += ["", "**评分口径**：专业匹配 30% + 已有基础 30% + 学历匹配 20% + 兴趣方向 20%。", ""]

    if top:
        lines += [
            f"## 三、重点方向分析：{top['icon']} {top['name']}",
            "",
            f"> {top.get('tagline', '')}",
            "",
            top.get("description", ""),
            "",
            f"- **方向类别**：{top.get('category', '')}",
            f"- **学历门槛**：{top.get('min_education', '')}",
            f"- **参考月薪**：{top.get('salary_range', '')}（行情参考，非实时）",
            f"- **发展前景**：{top.get('outlook', '')}",
            f"- **典型岗位**：{'、'.join(top.get('entry_roles', []))}",
            f"- **核心技能**：{'、'.join(top.get('core_skills', []))}",
            f"- **已具备**：{'、'.join(top.get('matched_skills', [])) or '暂无'}",
            f"- **还缺什么**：{'、'.join(top.get('missing_skills', [])) or '暂无，基础覆盖度很高'}",
            "",
            "**为什么推荐：**",
        ]
        lines += [f"- {x}" for x in top.get("reasons", [])]
        lines.append("")

        # 分数明细
        lines += [
            "| 维度 | 得分 | 权重 |",
            "|------|------|------|",
            f"| 专业匹配 | {top.get('major_score', 0):.1f} | 30% |",
            f"| 已有基础 | {top.get('knowledge_score', 0):.1f} | 30% |",
            f"| 学历匹配 | {top.get('education_score', 0):.1f} | 20% |",
            f"| 兴趣方向 | {top.get('interest_score', 0):.1f} | 20% |",
            "",
            "## 四、学习路线",
            "",
        ]
        for stage_no in (1, 2, 3, 4):
            stage = STAGE_META.get(stage_no, {})
            courses = roadmap_by_stage(top["id"]).get(stage_no, [])
            lines.append(f"### {stage.get('icon', '')} 阶段 {stage_no} · {stage.get('name', '')}")
            lines.append("")
            for c in courses:
                lines.append(f"- **{c['name']}**（{c.get('hours', 0)} 学时）— {c.get('summary', '')}")
            lines.append("")

        plan = build_learning_plan(profile, top["id"])
        lines += [
            "## 五、学习时间规划",
            "",
            f"按每周 **{plan['weekly_hours']} 小时** 投入，剩余 **{plan['pending_count']} 门课 / {plan['total_hours']} 学时**，约需 **{plan['estimated_weeks']} 周**。",
            "",
            "| 周次 | 课程 | 阶段 | 学时 |",
            "|------|------|------|------|",
        ]
        for row in plan["rows"]:
            lines.append(f"| {row['week_range']} | {row['course']} | {row['stage_name']} | {row['hours']} |")
        lines += ["", "## 六、行动建议", "",
                  "1. 先补齐缺技能中优先级最高的 2–3 项，不要一次铺开所有课程。",
                  "2. 每学完一个阶段，做一个小项目或作品，把成果写进简历。",
                  "3. 第 4 阶段开始投递，用项目复盘和面试题检验学习效果。",
                  "4. 关注目标城市和目标公司的真实 JD，对照核心技能微调学习计划。",
                  "",
                  "---",
                  "",
                  "*本报告由 Career Compass 的启发式推荐模型生成，仅供学习与求职规划参考，不构成任何就业承诺。*"]
    return "\n".join(lines)


def _major_name(major_id: str) -> str:
    from .data import major_by_id
    m = major_by_id(major_id)
    return m["name"] if m else "未选择专业"


def _course_name(course_id: str) -> str:
    c = course_by_id(course_id)
    return c["name"] if c else course_id
