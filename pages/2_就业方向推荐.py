# -*- coding: utf-8 -*-
"""就业方向推荐：60 个方向的匹配度排行与逐维度解释。"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.engine import WEIGHTS, match_level, recommend_directions, summary_line, top_directions
from compass.state import get_profile, set_selected_direction
from compass.ui import page_setup, sidebar_profile

page_setup("方向推荐", "🎯")
sidebar_profile()

profile = get_profile()
results = recommend_directions(profile)
top = results[0]

st.markdown("# 🎯 就业方向推荐")
st.caption(f"你的画像：{summary_line(profile)}　｜　按「专业 {WEIGHTS['major']:.0%} + 已有基础 {WEIGHTS['knowledge']:.0%} + 学历 {WEIGHTS['education']:.0%} + 兴趣 {WEIGHTS['interest']:.0%}」计算，仅供参考。")

k1, k2, k3, k4 = st.columns(4)
k1.metric("最推荐方向", f"{top['icon']} {top['name']}")
k2.metric("综合匹配度", f"{top['total_score']:.1f}%")
k3.metric("推荐等级", match_level(top["total_score"]))
k4.metric("核心技能缺口", f"{len(top['missing_skills'])} 项")

st.markdown("### 🥇 你的第一推荐")
with st.container(border=True):
    c1, c2 = st.columns([3, 1])
    with c1:
        st.markdown(f"## {top['icon']} {top['name']}")
        st.markdown(f"*{top['tagline']}*")
        st.write(top["description"])
        st.markdown(f"**典型岗位**：{' / '.join(top['entry_roles'])}　　**学历门槛**：{top['min_education']}　　**参考月薪**：{top['salary_range']}")
        st.markdown("**为什么推荐**：" + "；".join(top["reasons"]))
    with c2:
        st.markdown(
            f'<div style="text-align:center;padding-top:1.2rem"><div class="cc-score-label">综合匹配度</div>'
            f'<div class="cc-score-big">{top["total_score"]:.0f}<span style="font-size:1.3rem">%</span></div>'
            f'<div class="cc-pill" style="margin-top:.6rem">{match_level(top["total_score"])}</div></div>',
            unsafe_allow_html=True,
        )
        if st.button("看这个方向的学习路线 →", key="top_route", width="stretch"):
            set_selected_direction(top["id"])
            st.switch_page("pages/3_学习路线.py")

st.markdown("### 📊 综合匹配度 Top 10")
chart_df = pd.DataFrame([{"方向": r["name"], "综合匹配度": r["total_score"]} for r in results[:10]]).sort_values("综合匹配度")
fig = px.bar(chart_df, x="综合匹配度", y="方向", orientation="h", text="综合匹配度",
             color="综合匹配度", color_continuous_scale=["#c7d2fe", "#818cf8", "#4f46e5"])
fig.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
fig.update_layout(height=420, margin=dict(l=0, r=40, t=10, b=0), coloraxis_showscale=False, yaxis_title=None)
st.plotly_chart(fig, width="stretch")

tab1, tab2, tab3 = st.tabs(["🏆 Top 5 详细解读", "📋 全部方向排行", "🧮 评分说明"])

with tab1:
    for i, r in enumerate(results[:5], 1):
        label = f"{i}. {r['icon']} {r['name']} — {r['total_score']:.1f}% · {match_level(r['total_score'])}"
        with st.expander(label, expanded=(i == 1)):
            st.markdown(f"**{r['tagline']}**")
            st.write(r["description"])
            a, b, c, d = st.columns(4)
            a.metric("专业匹配", f"{r['major_score']:.0f}")
            b.metric("已有基础", f"{r['knowledge_score']:.0f}")
            c.metric("学历匹配", f"{r['education_score']:.0f}")
            d.metric("兴趣匹配", f"{r['interest_score']:.0f}")
            st.markdown("**推荐理由**")
            for x in r["reasons"]:
                st.markdown(f"- {x}")
            e, f = st.columns(2)
            with e:
                st.markdown("**✅ 已具备的核心技能**")
                st.write("、".join(r["matched_skills"]) or "暂无")
            with f:
                st.markdown("**📌 还缺什么**")
                st.write("、".join(r["missing_skills"]) or "暂无，基础覆盖度很高")
            b1, b2 = st.columns([1, 2])
            with b1:
                if st.button("看学习路线 →", key=f"go_route_{r['id']}", width="stretch"):
                    set_selected_direction(r["id"])
                    st.switch_page("pages/3_学习路线.py")
            with b2:
                st.caption(f"典型岗位：{' / '.join(r['entry_roles'])} ｜ 参考月薪：{r['salary_range']} ｜ 最低学历：{r['min_education']}")

with tab2:
    rows = []
    for r in results:
        rows.append({
            "排名": r["rank"], "方向": f"{r['icon']} {r['name']}", "类别": r["category"],
            "综合分": r["total_score"], "推荐等级": match_level(r["total_score"]),
            "专业": r["major_score"], "已有基础": r["knowledge_score"],
            "学历": r["education_score"], "兴趣": r["interest_score"],
            "核心技能": "、".join(r["core_skills"][:4]) + ("…" if len(r["core_skills"]) > 4 else ""),
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, height=520)
    st.download_button("⬇️ 下载全部方向评分 CSV", data=pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig"),
                       file_name="career_compass_direction_scores.csv", mime="text/csv")

with tab3:
    st.markdown("""
    **综合匹配度 = 专业匹配 × 30% + 已有基础 × 30% + 学历匹配 × 30% + 兴趣匹配 × 10%**

    | 维度 | 怎么算 |
    |---|---|
    | 专业匹配 | 内置「专业—方向适配矩阵」的 0–100 分（如：计算机科学与技术 → 后端开发 = 95） |
    | 已有基础 | 已学课程覆盖核心技能的比例 × 70% + 自评技能覆盖比例 × 30% |
    | 学历匹配 | 达到方向最低学历门槛 = 100；差一档 = 55；差两档及以上 = 20 |
    | 兴趣匹配 | 勾选的方向类别 = 100；没有填 = 60（中性）；选了其他类别 = 25 |
    """)
    st.info("这是 Career Compass 的启发式参考分，不是官方职业测评，也不构成就业承诺。方向和课程知识库为内置整理示例，请结合目标岗位 JD 实际判断。")
    st.caption("每条推荐都给出匹配理由与技能缺口（见 Top 5 详情），拒绝黑箱。")

st.markdown("---")
st.page_link("pages/3_学习路线.py", label="🗺️ 下一步：查看学习路线 →")
