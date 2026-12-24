# -*- coding: utf-8 -*-
"""报告导出：个人职业与学习规划报告（Word / PDF / JSON / 计划 CSV）。"""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from compass.engine import build_learning_plan, recommend_directions, top_directions
from compass.report import generate_report
from compass.report_export import build_docx_report, build_pdf_report
from compass.state import get_profile, get_selected_direction
from compass.ui import page_setup, sidebar_profile

page_setup("报告导出", "📄")
sidebar_profile()

profile = get_profile()
recs = recommend_directions(profile)
sid = get_selected_direction() or recs[0]["id"]
report = generate_report(profile, top_n=5, direction_id=sid)
docx_bytes = build_docx_report(report)
pdf_bytes = build_pdf_report(report)
plan = build_learning_plan(profile, sid)

st.markdown("# 📄 报告导出")
st.caption("把 Career Compass 的分析结果带走：一份 Word / PDF 职业与学习规划报告 + 方向评分 + 周计划。")

c1, c2, c3 = st.columns(3)
c1.metric("报告格式", "Word + PDF")
c2.metric("推荐方向数", f"{len(recs)}")
c3.metric("周计划课程", f"{plan['pending_count']} 门")

st.markdown("### 📥 下载")
d1, d2 = st.columns(2)
with d1:
    st.download_button("⬇️ Word 报告（.docx）", data=docx_bytes,
                       file_name="career_compass_report.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                       width="stretch", type="primary")
with d2:
    st.download_button("⬇️ PDF 报告（.pdf）", data=pdf_bytes,
                       file_name="career_compass_report.pdf", mime="application/pdf",
                       width="stretch", type="primary")

d3, d4 = st.columns(2)
with d3:
    export = {"profile": profile, "top_directions": [{"rank": r["rank"], "name": r["name"], "score": r["total_score"]} for r in recs[:10]]}
    st.download_button("⬇️ 画像 + 推荐 JSON", data=json.dumps(export, ensure_ascii=False, indent=2).encode("utf-8"),
                       file_name="career_compass_profile.json", mime="application/json", width="stretch")
with d4:
    if plan["rows"]:
        df = pd.DataFrame(plan["rows"])[["week_range", "course", "stage_name", "hours"]].copy()
        df.columns = ["周次", "课程", "阶段", "学时"]
    else:
        df = pd.DataFrame(columns=["周次", "课程", "阶段", "学时"])
    st.download_button("⬇️ 周学习计划 CSV", data=df.to_csv(index=False).encode("utf-8-sig"),
                       file_name="career_compass_study_plan.csv", mime="text/csv", width="stretch")

st.markdown("---")
st.markdown("### 👀 报告内容预览")
st.caption(f"Word 文件 {len(docx_bytes) / 1024:.0f} KB · PDF 文件 {len(pdf_bytes) / 1024:.0f} KB · 内容与下方预览一致")
with st.expander("点击展开报告内容（Markdown 预览）", expanded=False):
    with st.container(height=480, border=False):
        st.markdown(report)

st.markdown("---")
st.caption("提示：报告基于当前会话中的个人画像生成。改画像后回到「个人画像」保存即可重新生成。")
