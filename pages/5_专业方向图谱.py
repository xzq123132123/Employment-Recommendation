# -*- coding: utf-8 -*-
"""专业方向图谱：专业 × 就业方向的适配矩阵与核心课程。"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.data import course_by_id, direction_by_id, load_directions, load_majors, major_by_id
from compass.ui import page_setup, sidebar_profile

page_setup("专业方向图谱", "🕸️")
sidebar_profile()

majors = load_majors()
directions = load_directions()
names = {m["id"]: m["name"] for m in majors}
maj_index = next((i for i, m in enumerate(majors) if m["id"] == "cs"), 0)

st.markdown("# 🕸️ 专业方向图谱")
st.caption("从专业看方向：这个专业最适合去哪？适配分数来自内置的「专业—方向适配矩阵」，是启发式参考。")
st.caption("这里展示 40 个有详细画像的本科专业；想查 1026 个专业全量目录（本科 845 + 硕士 181），请去「专业大全」。")
st.page_link("pages/8_专业大全.py", label="🎓 查看 1026 个专业全量目录（本+硕） →")

sel = st.selectbox("选择专业", [m["id"] for m in majors], index=maj_index, format_func=lambda x: names[x])
major = major_by_id(sel)

top_fit = sorted(((d["id"], major.get("direction_fit", {}).get(d["id"], 20)) for d in directions), key=lambda kv: -kv[1])
top1 = direction_by_id(top_fit[0][0])
a, b, c = st.columns(3)
a.metric("第一适配方向", f"{top1['icon']} {top1['name']}")
b.metric("适配度 ≥ 70 的方向", f"{sum(1 for _, v in top_fit if v >= 70)} 个")
c.metric("核心课程", f"{len(major.get('core_course_ids', []))} 门")

with st.container(border=True):
    st.markdown(f"## {major['name']}")
    st.caption(f"{major['category']} · {major['degree']}")
    st.write(major["summary"])

tab1, tab2, tab3 = st.tabs(["📊 该专业的适配排行", "🧩 全专业适配矩阵", "📚 该专业核心课程"])

with tab1:
    top_show = top_fit[:15]
    st.caption("仅展示适配度最高的 15 个方向；完整 300 个方向的矩阵在下一个页签。")
    fit_df = pd.DataFrame([{"方向": direction_by_id(k)["name"], "适配度": v} for k, v in top_show]).sort_values("适配度")
    fig = px.bar(fit_df, x="适配度", y="方向", orientation="h", text="适配度",
                 color="适配度", color_continuous_scale=["#c7d2fe", "#818cf8", "#4e46e5"])
    fig.update_traces(texttemplate="%{text:.0f}", textposition="outside")
    fig.update_layout(height=560, margin=dict(l=0, r=40, t=10, b=0), coloraxis_showscale=False)
    st.plotly_chart(fig, width="stretch")
    st.caption("适配度是专业背景与方向的匹配程度；最终推荐还会叠加你已学课程、技能、学历与兴趣。")

with tab2:
    st.caption("全量矩阵有 40 个详细画像专业 × 300 个就业方向，比较密；默认收起，需要对比时再展开。")
    with st.expander("展开 40 × 300 全专业适配矩阵（较大）", expanded=False):
        matrix = pd.DataFrame(index=[m["name"] for m in majors], columns=[d["name"] for d in directions], dtype=float)
        for m in majors:
            for d in directions:
                matrix.loc[m["name"], d["name"]] = m.get("direction_fit", {}).get(d["id"], 20)
        fig2 = px.imshow(matrix.values, x=list(matrix.columns), y=list(matrix.index), text_auto=False,
                         color_continuous_scale="YlOrRd", aspect="auto",
                         labels={"x": "就业方向", "y": "专业", "color": "适配度"})
        fig2.update_layout(height=1000, margin=dict(l=0, r=0, t=10, b=0),
                           xaxis=dict(tickangle=-45, tickfont=dict(size=8)), yaxis=dict(tickfont=dict(size=10)))
        st.plotly_chart(fig2, width="stretch")
        st.caption("横轴是就业方向，纵轴是专业；颜色越深适配度越高（0–100），悬停可看具体数值。")

with tab3:
    for cid in major.get("core_course_ids", []):
        c = course_by_id(cid)
        if not c:
            continue
        st.markdown(
            f'<div class="cc-course"><b>{c["name"]}</b>　<span class="cc-pill">{c.get("hours", 0)} 学时</span>'
            f'<div class="cc-course-meta">{c.get("summary", "")} · 技能：{"、".join(c.get("skills", []))}</div></div>',
            unsafe_allow_html=True,
        )
    st.caption("这些是「专业基础」层面的常见课程。进阶课程请看各方向的「学习路线」。")

st.markdown("---")
st.info("不知道从哪看起？先到「个人画像」填 30 秒，然后去「方向推荐」看按你情况排名前 5 的方向。")
