# -*- coding: utf-8 -*-
"""报告导出：个人职业与学习规划报告（Word / PDF / JSON / 计划 CSV）。"""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from compass.agent_loop import list_agent_runs
from compass.database import is_database_configured, load_goal_record
from compass.engine import build_learning_plan, recommend_directions, top_directions
from compass.progress import load_progress
from compass.report import generate_plan_only_report, generate_report
from compass.report_export import build_docx_report, build_pdf_report
from compass.state import get_profile, get_selected_direction
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("报告导出", "📄")
sidebar_profile()


@st.cache_data(show_spinner=False, max_entries=4)
def _cached_report_bundle(profile: dict, direction_id: str, goal: dict | None, agent_runs: list,
                          progress: dict):
    """报告与 Word/PDF 生成约 0.3s；缓存后同一份输入不再每次 rerun 重建。"""
    report = generate_report(profile, top_n=5, direction_id=direction_id, goal=goal,
                             agent_runs=agent_runs, progress=progress)
    docx_bytes = build_docx_report(report)
    pdf_bytes = build_pdf_report(report)
    plan_only_report = generate_plan_only_report(profile, direction_id, goal=goal, progress=progress)
    return report, docx_bytes, pdf_bytes, plan_only_report, build_docx_report(plan_only_report), build_pdf_report(plan_only_report)


profile = get_profile()
recs = recommend_directions(profile)
sid = get_selected_direction() or recs[0]["id"]
user_id = st.session_state.get("cc_user_id")
if "goal_agent" not in st.session_state:
    st.session_state["goal_agent"] = None
    if user_id and is_database_configured():
        try:
            st.session_state["goal_agent"] = load_goal_record(str(user_id))
        except Exception:
            st.session_state["goal_agent"] = None
goal = st.session_state.get("goal_agent")
if goal:
    sid = goal.get("direction_id") or sid
agent_runs = list_agent_runs(str(user_id) if user_id else None, 20)
progress = load_progress()
report, docx_bytes, pdf_bytes, plan_only_report, plan_only_docx, plan_only_pdf = _cached_report_bundle(
    profile, sid, goal, agent_runs, progress)
plan = build_learning_plan(profile, sid)
plan_rows = (goal.get("plan_snapshot") or goal.get("plan_rows") or []) if goal else plan["rows"]

compact_header("CAREER COMPASS · 报告导出", "📄 报告导出",
               "把 Career Compass 的分析结果带走：一份 Word / PDF 职业与学习规划报告 + 方向评分 + 周计划。有激活的目标学习 Agent 目标时，报告还会带上目标诊断、阶段目标、复盘记录与效果评估。",
               ["📘 Word / PDF", "🎯 只导出学习计划", "🧾 JSON / CSV"])

c1, c2, c3 = st.columns(3)
c1.metric("报告格式", "Word + PDF")
c2.metric("推荐方向数", f"{len(recs)}")
c3.metric("周计划课程", f"{len(plan_rows) or plan['pending_count']} 门")

st.markdown("### 📦 导出中心")
tab_full, tab_plan_only, tab_data = st.tabs(["📘 完整职业报告", "🎯 只要学习计划", "🧾 数据文件"])

with tab_full:
    st.caption(f"一份完整报告：画像 → 推荐 → 学习路线 → 时间规划 → 进度 → 目标诊断 → 阶段目标 → 复盘 → 评估。Word {len(docx_bytes) / 1024:.0f} KB · PDF {len(pdf_bytes) / 1024:.0f} KB")
    d1, d2 = st.columns(2)
    with d1:
        st.download_button("⬇️ 下载完整报告 Word（.docx）", data=docx_bytes,
                           file_name="career_compass_report.docx",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                           width="stretch", type="primary", key="download_full_docx")
    with d2:
        st.download_button("⬇️ 下载完整报告 PDF（.pdf）", data=pdf_bytes,
                           file_name="career_compass_report.pdf", mime="application/pdf",
                           width="stretch", type="primary", key="download_full_pdf")
    with st.expander("👀 查看完整报告内容（Markdown 预览）", expanded=False):
        with st.container(height=480, border=False):
            st.markdown(report)

with tab_plan_only:
    st.caption("不想带走整份职业报告？只导出当前学习计划：当前目标、阶段目标、周学习计划与进度复盘。")
    e1, e2 = st.columns(2)
    with e1:
        st.download_button("⬇️ 当前学习计划 Word（.docx）", data=plan_only_docx,
                           file_name="career_compass_current_plan.docx",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                           width="stretch", key="download_plan_only_docx")
    with e2:
        st.download_button("⬇️ 当前学习计划 PDF（.pdf）", data=plan_only_pdf,
                           file_name="career_compass_current_plan.pdf", mime="application/pdf",
                           width="stretch", key="download_plan_only_pdf")
    with st.expander("查看「当前学习计划」预览", expanded=False):
        st.markdown(plan_only_report)

with tab_data:
    st.caption("要自己二次分析？这里下载结构化数据文件。")
    d3, d4 = st.columns(2)
    with d3:
        export = {"profile": profile, "top_directions": [{"rank": r["rank"], "name": r["name"], "score": r["total_score"]} for r in recs[:10]],
                  "learning_goal": goal, "agent_runs": agent_runs[:20]}
        st.download_button("⬇️ 画像 + 推荐 JSON", data=json.dumps(export, ensure_ascii=False, indent=2).encode("utf-8"),
                           file_name="career_compass_profile.json", mime="application/json", width="stretch")
    with d4:
        if plan_rows:
            df = pd.DataFrame(plan_rows)[["week_range", "course", "stage_name", "hours"]].copy()
            df.columns = ["周次", "课程", "阶段", "学时"]
        else:
            df = pd.DataFrame(columns=["周次", "课程", "阶段", "学时"])
        st.download_button("⬇️ 周学习计划 CSV", data=df.to_csv(index=False).encode("utf-8-sig"),
                           file_name="career_compass_study_plan.csv", mime="text/csv", width="stretch")

st.markdown("---")
st.caption("提示：报告基于当前会话中的个人画像生成。改画像后回到「个人画像」保存即可重新生成。")
