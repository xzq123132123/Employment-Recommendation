# -*- coding: utf-8 -*-
"""学习计划：按每周可投入时间，把学习路线排成周计划。"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.data import direction_by_id
from compass.engine import STAGE_META, build_learning_plan, match_level, recommend_directions
from compass.state import get_profile, get_selected_direction, set_selected_direction
from compass.ui import page_setup, sidebar_profile

page_setup("学习计划", "🗓️")
sidebar_profile()

profile = get_profile()
results = recommend_directions(profile)
ordered = [r["id"] for r in results]
saved = get_selected_direction()
default_id = saved if saved in ordered else ordered[0]

st.markdown("# 🗓️ 我的学习计划")
st.caption("把「想学」变成「这周学什么」：按你的每周可投入时间自动排出一个可执行的周计划。")

opts = {r["id"]: f"{r['icon']} {r['name']} · 匹配 {r['total_score']:.0f}%" for r in results}
sid = st.selectbox("选择方向", ordered, index=ordered.index(default_id), format_func=lambda x: opts[x], key="plan_direction")
if sid != saved:
    set_selected_direction(sid)
direction = direction_by_id(sid)

sl, sr = st.columns([2, 1])
with sl:
    sim_weekly = st.slider("如果每周学习（小时）", 1, 40, int(profile.get("weekly_hours", 10)), key="plan_sim_weekly")
with sr:
    st.caption("💡 拖动滑块，下面的时间线会即时更新。")
tp = dict(profile, weekly_hours=sim_weekly)
plan = build_learning_plan(tp, sid)

c = st.columns(3)
c[0].metric("待学课程", f"{plan['pending_count']} 门")
c[1].metric("待学学时", f"{plan['total_hours']} h")
c[2].metric("预计完成", f"{plan['estimated_weeks']} 周")

target = int(profile.get("target_weeks", 12))
if plan["estimated_weeks"] <= target:
    st.success(f"🎯 按每周 {sim_weekly} 小时的节奏，预计 {plan['estimated_weeks']} 周完成，在你的 {target} 周目标之内。")
else:
    need = max(1, round(plan["total_hours"] / max(target, 1)))
    st.warning(f"⏳ 按每周 {sim_weekly} 小时预计需要 {plan['estimated_weeks']} 周，超过你的 {target} 周目标。把每周时间提高到约 {need} 小时，或减少待学课程，就能按期完成。")

if not plan["rows"]:
    st.success("🎉 这个方向的课程都已经被你标记为已学了，没有需要排期的课程。")
else:
    st.markdown("### 🚀 第一周从这里开始")
    first = plan["rows"][0]
    st.info(f"**第 {first['week_start']} 周**：先学《{first['course']}》· {first['hours']} 学时 · {first['stage_name']}")

    plan_df = pd.DataFrame(plan["rows"])
    show = plan_df[["week_range", "course", "stage_name", "hours", "weeks"]].copy()
    show.columns = ["周次", "课程", "阶段", "学时", "预计周数"]

    st.markdown("### 📈 学习时间线")
    fig = px.bar(plan_df, x="weeks", y="course", base="week_start", orientation="h",
                 color="stage_name", labels={"weeks": "周数", "course": "课程", "stage_name": "阶段"},
                 color_discrete_sequence=["#818cf8", "#38bdf8", "#34d399", "#fbbf24"])
    fig.update_layout(height=max(360, 26 * len(plan_df) + 90), margin=dict(l=0, r=20, t=10, b=0), legend_title_text="阶段")
    st.plotly_chart(fig, width="stretch")
    st.caption("横轴 = 从第 1 周开始的累计周数。每一条代表一门课的预计排期。")

    with st.expander(f"📅 周计划明细表（{len(show)} 条）", expanded=False):
        st.dataframe(show, width="stretch", hide_index=True, height=min(520, 40 + 35 * len(show)))
        st.download_button("⬇️ 下载我的周学习计划 CSV", data=show.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"career_compass_study_plan_{sid}.csv", mime="text/csv")

st.markdown("---")
st.markdown("### 🧭 里程碑")
for i in (1, 2, 3, 4):
    stage_rows = [r for r in plan["rows"] if r["stage"] == i]
    if stage_rows:
        st.markdown(f"- {STAGE_META[i]['icon']} **{STAGE_META[i]['name']}**：第 {stage_rows[0]['week_start']}–{stage_rows[-1]['week_end']} 周 · {len(stage_rows)} 门课")

st.page_link("pages/7_报告导出.py", label="📄 把这份计划导出成报告 →")
