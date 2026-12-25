# -*- coding: utf-8 -*-
"""🎯 目标学习 Agent：目标 → 可行性诊断 → 周计划 → 复盘 → 自动重排。"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from compass.database import clear_goal_record, is_database_configured, load_goal_record, save_goal_record
from compass.engine import recommend_directions
from compass.goal_agent import build_goal_plan, replan_goal, review_goal, start_goal
from compass.progress import load_progress
from compass.state import get_profile
from compass.ui import hero, page_setup, sidebar_profile

page_setup("目标学习 Agent", "🎯")
sidebar_profile()

profile = get_profile()
recs = recommend_directions(profile)
user_id = st.session_state.get("cc_user_id")
can_persist = bool(user_id and is_database_configured())

if "goal_agent" not in st.session_state:
    st.session_state["goal_agent"] = None
    if can_persist:
        try:
            st.session_state["goal_agent"] = load_goal_record(str(user_id))
        except Exception:
            st.session_state["goal_agent"] = None

hero(
    "CAREER COMPASS · GOAL LEARNING AGENT",
    "把目标，变成每周能执行的动作",
    "说清楚你想在多久内达到什么目标。Agent 会读取你的画像，拆解技能缺口，调用学习计划引擎生成周计划；之后根据学习打卡自动复盘、落后就重排。",
    ["🎯 目标拆解", "🧰 调用推荐 / 课程 / 计划工具", "🔄 复盘后自动重排"],
)

if st.session_state.pop("goal_flash", None):
    st.success(st.session_state.get("_goal_flash_text", ""))

st.markdown("### 🧭 Agent 工作流")
st.caption("① 读取画像 → ② 分析方向与技能缺口 → ③ 生成周计划 → ④ 按打卡复盘 → ⑤ 落后自动重排")


def _save_goal(goal: dict | None) -> None:
    try:
        if can_persist and goal is not None:
            save_goal_record(str(user_id), goal)
    except Exception:
        pass


def _clear_goal() -> None:
    st.session_state["goal_agent"] = None
    if can_persist:
        try:
            clear_goal_record(str(user_id))
        except Exception:
            pass


goal = st.session_state.get("goal_agent")

if not goal:
    st.markdown("### 🎯 说出你的目标")
    st.caption("像对学习顾问说话一样填写：选目标方向，再定一个希望完成的周期。")

    with st.form("goal_agent_form"):
        direction_id = st.selectbox(
            "目标方向",
            options=[r["id"] for r in recs],
            format_func=lambda x: f"{next(r['icon'] for r in recs if r['id']==x)} {next(r['name'] for r in recs if r['id']==x)} · 匹配 {next(r['total_score'] for r in recs if r['id']==x):.0f}%",
            key="goal_direction",
        )
        c1, c2 = st.columns(2)
        with c1:
            target_weeks = st.number_input("希望在多少周内完成", min_value=4, max_value=52,
                                            value=int(profile.get("target_weeks", 12)), step=1)
        with c2:
            weekly_hours = st.number_input("每周可投入（小时）", min_value=1, max_value=40,
                                            value=int(profile.get("weekly_hours", 10)), step=1)
        goal_text = st.text_input("一句话目标（可选）", placeholder="例如：8 周后能投后端实习")
        submitted = st.form_submit_button("🚀 让 Agent 帮我定计划", type="primary", width="stretch")

    if submitted:
        st.session_state["goal_draft"] = build_goal_plan(profile, direction_id, int(target_weeks), int(weekly_hours), goal_text)
        st.rerun()

    draft = st.session_state.get("goal_draft")
    if draft:
        st.markdown("---")
        st.markdown("### 🤖 Agent 的可行性诊断")
        st.markdown(f"**🎯 目标**：{draft['goal_text']}　·　**方向**：{draft['icon']} {draft['direction_name']}（当前匹配 {draft['match_score']:.1f}%）")
        d1, d2, d3, d4 = st.columns(4)
        d1.metric("目标周期", f"{draft['target_weeks']} 周")
        d2.metric("每周投入", f"{draft['weekly_hours']} 小时")
        d3.metric("待学学时", f"{draft['total_hours']} h")
        d4.metric("预计完成", f"{draft['estimated_weeks']} 周")
        (st.success if draft["feasible"] else st.warning)(draft["verdict"])
        st.caption("🪜 执行轨迹：" + " → ".join(draft["trace"]))

        if not draft["feasible"]:
            b1, b2 = st.columns(2)
            with b1:
                if draft.get("required_weekly") and st.button(f"⚡ 按建议每周 {draft['required_weekly']} 小时重新排期", key="goal_adopt_weekly"):
                    st.session_state["goal_draft"] = build_goal_plan(profile, draft["direction_id"], draft["target_weeks"], draft["required_weekly"], draft["goal_text"])
                    st.rerun()
            with b2:
                if st.button(f"🗓️ 把目标周期改为 {draft['estimated_weeks']} 周", key="goal_adopt_weeks"):
                    st.session_state["goal_draft"] = build_goal_plan(profile, draft["direction_id"], draft["estimated_weeks"], draft["weekly_hours"], draft["goal_text"])
                    st.rerun()

        if draft["missing_skills"]:
            st.markdown("**🧩 Agent 找到的核心技能缺口**：" + "、".join(draft["missing_skills"]))

        st.markdown("**📅 Agent 拆出的阶段目标**")
        st.dataframe(pd.DataFrame(draft["stages"]).rename(columns={"stage": "阶段", "name": "阶段名", "start": "起始周", "end": "结束周", "count": "课程数", "hours": "学时"})[["阶段", "阶段名", "起始周", "结束周", "课程数", "学时"]], width="stretch", hide_index=True)

        st.markdown("**🗓️ 周计划预览**")
        show = pd.DataFrame(draft["plan_rows"]).rename(columns={"week_range": "周次", "course": "课程", "stage_name": "阶段", "hours": "学时"})[["周次", "课程", "阶段", "学时"]]
        st.dataframe(show, width="stretch", hide_index=True, height=min(360, 42 + 35 * len(show)))

        x1, x2 = st.columns([1.4, 1])
        with x1:
            if st.button("✅ 确认，开始执行这个目标", type="primary", width="stretch", key="goal_start_btn"):
                st.session_state["goal_agent"] = start_goal(draft)
                _save_goal(st.session_state["goal_agent"])
                st.session_state.pop("goal_draft", None)
                st.rerun()
        with x2:
            if st.button("✏️ 重新设定目标", width="stretch", key="goal_reset_draft"):
                st.session_state.pop("goal_draft", None)
                st.rerun()
else:
    st.markdown("---")
    st.markdown("### 🎯 进行中的目标")
    st.markdown(f"**{goal.get('goal_text', '')}**　·　{goal.get('icon', '🎯')} {goal.get('direction_name', '')}")

    rev = review_goal(goal, profile, load_progress())
    start_d = date.fromisoformat(goal["start_date"])
    deadline = start_d + timedelta(weeks=int(goal.get("target_weeks", 12)))
    g1, g2, g3, g4 = st.columns(4)
    g1.metric("进度", f"{rev['progress_pct']:.0f}%")
    g2.metric("已投入", f"{rev['actual_hours']} 小时")
    g3.metric("已过时间", f"{rev['time_pct']:.0f}%")
    g4.metric("距截止", f"{max(0, (deadline - date.today()).days)} 天")
    st.progress(min(1.0, rev["progress_pct"] / 100))
    st.caption(f"开始 {goal['start_date']} · 目标截止 {deadline.isoformat()} · 当前第 {rev['current_week']} / {goal['target_weeks']} 周 · 周投入 {goal['weekly_hours']} 小时 · 第 {goal.get('version', 1)} 版计划")

    status_icon = {"落后": "🔴", "正常": "🟢", "领先": "🚀", "已到期限": "⏰", "刚启动": "🌱"}.get(rev["status"], "•")
    st.markdown(f"**{status_icon} Agent 复盘：{rev['status']}**")
    st.info(rev["advice"])
    if rev.get("current_courses"):
        st.markdown("**📌 本周任务**：" + "；".join(f"《{c}》" for c in rev["current_courses"]))
    if rev.get("next_courses"):
        st.markdown("**➡️ 下一门建议**：《" + rev["next_courses"][0] + "》")

    b1, b2, b3 = st.columns([1.2, 1, 1])
    with b1:
        if st.button("🔄 让 Agent 重新规划", type="primary", width="stretch", key="goal_replan_btn"):
            new_goal, message = replan_goal(goal, profile)
            st.session_state["goal_agent"] = new_goal
            _save_goal(new_goal)
            st.session_state["_goal_flash_text"] = message
            st.session_state["goal_flash"] = True
            st.rerun()
    with b2:
        if st.button("✅ 完成目标", width="stretch", key="goal_complete_btn"):
            st.session_state["_goal_flash_text"] = "🎉 目标已标记为完成！可以去「报告导出」把成果带走。"
            st.session_state["goal_flash"] = True
            _clear_goal()
            st.rerun()
    with b3:
        if st.button("❌ 放弃目标", width="stretch", key="goal_abandon_btn"):
            _clear_goal()
            st.session_state.pop("goal_draft", None)
            st.rerun()

    st.page_link("pages/11_学习打卡.py", label="✅ 完成学习后去「学习打卡」记录 →")

st.markdown("---")
st.caption("目标学习 Agent 只是学习规划助手：推荐与计划基于内置知识库的启发式规则，不构成就业承诺；请按自己的节奏调整。")
