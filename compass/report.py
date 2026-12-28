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
from .progress import get_stats, load_progress


def generate_report(profile: dict, top_n: int = 5, direction_id: str | None = None,
                    goal: dict | None = None, agent_runs: list[dict] | None = None,
                    progress: dict | None = None) -> str:
    recs = recommend_directions(profile)
    top = next((r for r in recs if r["id"] == direction_id), None) if direction_id else None
    top = top or (recs[0] if recs else None)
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
    lines += ["", "**评分口径**：专业匹配 30% + 已有基础 30% + 学历匹配 30% + 兴趣方向 10%。", ""]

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
            f"| 学历匹配 | {top.get('education_score', 0):.1f} | 30% |",
            f"| 兴趣方向 | {top.get('interest_score', 0):.1f} | 10% |",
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

        if progress is None:
            progress = load_progress()
        pstats = get_stats(progress)
        lines += ["", "## 六、学习进度与打卡", "",
                  f"- **已学课程**：{len(profile.get('learned_courses', []))} 门",
                  f"- **累计打卡**：{pstats['total_checkins']} 次 · {pstats['total_minutes']} 分钟",
                  f"- **连续打卡**：{pstats['streak']} 天"]
        if progress.get("checkins"):
            lines += ["", "| 日期 | 课程 | 分钟 | 备注 |", "|------|------|------|------|"]
            for ck in progress["checkins"][-10:]:
                note = str(ck.get("note", "")).replace("|", "／").replace("\n", " ")
                lines.append(f"| {ck.get('date', '')} | {_course_name(ck.get('course_id', ''))} | {ck.get('minutes', 0)} | {note} |")
        else:
            lines.append("\n暂无打卡记录。")

        if goal:
            lines += _agent_report_sections(goal, profile, progress, agent_runs or [])
            action_no = "十一"
        else:
            action_no = "七"
        lines += ["", f"## {action_no}、行动建议", "",
                  "1. 先补齐缺技能中优先级最高的 2–3 项，不要一次铺开所有课程。",
                  "2. 每学完一个阶段，做一个小项目或作品，把成果写进简历。",
                  "3. 第 4 阶段开始投递，用项目复盘和面试题检验学习效果。",
                  "4. 关注目标城市和目标公司的真实 JD，对照核心技能微调学习计划。",
                  "",
                  "---",
                  "",
                  "*本报告由 Career Compass 的启发式推荐模型生成，仅供学习与求职规划参考，不构成任何就业承诺。*"]
    return "\n".join(lines)


def _agent_report_sections(goal: dict, profile: dict, progress: dict, agent_runs: list[dict]) -> list[str]:
    """目标学习 Agent 的：目标诊断 / 阶段目标 / 复盘记录 / 效果评估。"""
    from .agent_loop import evaluate_goal_health
    from .goal_agent import review_goal

    lines = ["", "## 七、目标学习 Agent 目标诊断", "",
             f"- **原始目标**：{goal.get('goal_text', '')}",
             f"- **目标方向**：{goal.get('icon', '')} {goal.get('direction_name', '')}（匹配度 {goal.get('match_score', 0):.1f}%）",
             f"- **目标周期**：{goal.get('target_weeks', '')} 周 · **每周投入**：{goal.get('weekly_hours', '')} 小时",
             f"- **待学学时**：{goal.get('total_hours', 0)} 学时 · **预计完成**：{goal.get('estimated_weeks', '')} 周 · **最低可行**：{goal.get('min_feasible_weeks', '')} 周",
             f"- **可行性诊断**：{goal.get('verdict', '')}"]
    if goal.get("required_weekly"):
        lines.append(f"- **建议每周投入**：{goal.get('required_weekly', '')} 小时")
    lines.append(f"- **核心技能缺口**：{'、'.join(goal.get('missing_skills', [])) or '暂无'}")
    lines.append(f"- **开始日期**：{goal.get('start_date', '')} · **当前版本**：第 {goal.get('version', 1)} 版")
    lines += ["", "## 八、阶段目标（Agent 拆解）", "",
              "| 阶段 | 阶段名 | 起始周 | 结束周 | 课程数 | 学时 |",
              "|------|--------|--------|--------|--------|------|"]
    for stg in goal.get("stages", []):
        lines.append(f"| {stg.get('stage', '')} | {stg.get('name', '')} | {stg.get('start', '')} | {stg.get('end', '')} | {stg.get('count', '')} | {stg.get('hours', '')} |")
    active_rows = goal.get("plan_snapshot") or goal.get("plan_rows") or []
    if active_rows:
        lines += ["", "**当前执行周计划**", "", "| 周次 | 课程 | 阶段 | 学时 |", "|------|------|------|------|"]
        for row in active_rows:
            lines.append(f"| {row.get('week_range', '')} | {str(row.get('course', '')).replace('|', '／')} | {row.get('stage_name', '')} | {row.get('hours', '')} |")
    lines += ["", "## 九、复盘记录", ""]
    try:
        rev = review_goal(goal, profile, progress)
        lines += [f"- **当前复盘**：{rev.get('status', '')} · 完成进度 {rev.get('progress_pct', 0):.0f}% · 时间进度 {rev.get('time_pct', 0):.0f}% · 已投入 {rev.get('actual_hours', 0)} 小时",
                  f"- **复盘建议**：{rev.get('advice', '')}"]
    except Exception:
        lines.append("- 当前复盘：暂无")
    lines.append(f"- **最近一次自动复盘**：{goal.get('last_auto_message') or '暂无自动复盘记录'}")
    lines.append(f"- **计划重排记录**：第 {goal.get('version', 1)} 版 · 已重排 {goal.get('replan_count', 0)} 次")
    if agent_runs:
        lines += ["", "**最近 Agent 运行记录**："]
        for run in agent_runs[:5]:
            ev = run.get("evaluation") or {}
            lines.append(f"- `{run.get('run_id', '')}` · {run.get('goal_text', '')} · {len(run.get('steps', []))} 步 · {run.get('decision_source', '')} · {run.get('status', '')} · 评估通过：{'是' if ev.get('passed') else '否'}")
    lines += ["", "## 十、效果评估", ""]
    try:
        health = evaluate_goal_health(goal, profile, progress)
        lines += [f"- **完成率**：{health.get('completion_rate', 0):.0%} · **时间进度**：{health.get('time_elapsed_rate', 0):.0%} · **进度差**：{health.get('progress_gap', 0):.0f} 个百分点",
                  f"- **风险等级**：{health.get('risk', '')} · **在轨判断**：{'✅ 在轨' if health.get('on_track') else '⚠️ 偏离'}",
                  f"- **评估标准**：{health.get('criteria', '')}"]
    except Exception:
        lines.append("- 效果评估：暂无")
    return lines


def generate_plan_only_report(profile: dict, direction_id: str, goal: dict | None = None,
                              progress: dict | None = None) -> str:
    """只导出当前学习计划：目标、阶段目标、周计划、当前进度（不带完整职业报告）。"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"# Career Compass 当前学习计划", "", f"> 生成时间：{now}", ""]
    if goal:
        lines += [f"## 🎯 当前目标：{goal.get('goal_text', '')}", "",
                  f"- **方向**：{goal.get('icon', '')} {goal.get('direction_name', '')}",
                  f"- **目标周期**：{goal.get('target_weeks', '')} 周 · **每周投入**：{goal.get('weekly_hours', '')} 小时",
                  f"- **可行性诊断**：{goal.get('verdict', '')}",
                  f"- **核心技能缺口**：{'、'.join(goal.get('missing_skills', [])) or '暂无'}",
                  "", "## 阶段目标", "", "| 阶段 | 阶段名 | 起始周 | 结束周 | 课程数 | 学时 |",
                  "|------|--------|--------|--------|--------|------|"]
        for stg in goal.get("stages", []):
            lines.append(f"| {stg.get('stage', '')} | {stg.get('name', '')} | {stg.get('start', '')} | {stg.get('end', '')} | {stg.get('count', '')} | {stg.get('hours', '')} |")
        rows = goal.get("plan_snapshot") or goal.get("plan_rows") or []
    else:
        from .data import direction_by_id
        d = direction_by_id(direction_id) or {}
        plan = build_learning_plan(profile, direction_id)
        lines += [f"## 🎯 当前方向：{d.get('icon', '')} {d.get('name', '')}", "",
                  f"- **每周投入**：{plan.get('weekly_hours', '')} 小时 · **待学课程**：{plan.get('pending_count', '')} 门 · **总学时**：{plan.get('total_hours', '')}",
                  f"- **预计完成**：{plan.get('estimated_weeks', '')} 周", ""]
        rows = plan.get("rows", [])
    lines += ["", "## 周学习计划", "", "| 周次 | 课程 | 阶段 | 学时 |", "|------|------|------|------|"]
    for row in rows:
        lines.append(f"| {row.get('week_range', '')} | {row.get('course', '')} | {row.get('stage_name', '')} | {row.get('hours', '')} |")
    if goal and progress is not None:
        try:
            from .goal_agent import review_goal
            rev = review_goal(goal, profile, progress)
            lines += ["", "## 当前进度复盘", "",
                      f"- **状态**：{rev.get('status', '')} · 完成进度 {rev.get('progress_pct', 0):.0f}% · 时间进度 {rev.get('time_pct', 0):.0f}%",
                      f"- **建议**：{rev.get('advice', '')}"]
        except Exception:
            pass
    lines += ["", "---", "", "*本学习计划由 Career Compass 生成，仅供学习规划参考。*"]
    return "\n".join(lines)


def _major_name(major_id: str) -> str:
    from .data import major_by_id
    m = major_by_id(major_id)
    return m["name"] if m else "未选择专业"


def _course_name(course_id: str) -> str:
    c = course_by_id(course_id)
    return c["name"] if c else course_id
