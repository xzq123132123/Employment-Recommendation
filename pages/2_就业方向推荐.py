# -*- coding: utf-8 -*-
"""就业方向推荐：300 个方向的匹配度排行与逐维度解释。"""
from __future__ import annotations

import html

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.engine import WEIGHTS, match_level, recommend_directions, summary_line, top_directions
from compass.state import get_profile, set_selected_direction
from compass.ui import compact_header, page_setup, sidebar_profile
from compass.data import course_by_id, direction_by_id, load_directions, load_majors, major_by_id

page_setup("方向探索", "🧭")
sidebar_profile()

if st.session_state.pop("_profile_saved_flash", False):
    st.success("✅ 画像已保存！下面是你的专属方向推荐 Top 3。")
if st.session_state.pop("_profile_empty_warn", False):
    st.warning("你还没有选择已学课程或自评技能；回到「个人画像」补充后，匹配度会更准确。")

_dir_total = len(load_directions())
compact_header("CAREER COMPASS · 方向探索", "🧭 方向探索",
               f"两种视角看方向：🎯 按我的画像看推荐（{_dir_total} 个方向排行 + Top 5 理由）；🕸️ 按专业看适配图谱。",
               [f"🎯 {_dir_total} 个方向排行", "🕸️ 专业方向图谱"])

_cur_prof = get_profile()
_cur_targets = [direction_by_id(tid) for tid in (_cur_prof.get("target_directions") or []) if direction_by_id(tid)]
if _cur_targets:
    _t_str = " / ".join(f"{t['icon']} {t['name']}" for t in _cur_targets)
    tc1, tc2 = st.columns([3.2, 1.3], gap="small")
    with tc1:
        st.info(f"🎯 你已在「个人画像」中指定期望岗位：**{_t_str}**，无需再筛选岗位，可直接前往规划学习路线；若想顺便看看其他备选方向，可继续浏览下方排行。")
    with tc2:
        st.page_link("pages/3_学习路线.py", label="🗺️ 直接规划我的期望岗位路线 →", width="stretch")

view = st.segmented_control(
    "选择视角",
    options=["🎯 为我推荐", "🕸️ 专业方向图谱"],
    default="🎯 为我推荐",
    required=True,
    label_visibility="collapsed",
    key="direction_explore_view",
) or "🎯 为我推荐"

if view == "🎯 为我推荐":
    profile = get_profile()
    results = recommend_directions(profile)
    top = results[0]

    st.markdown("### 🎯 为我推荐：就业方向推荐")
    st.caption(f"你的画像：{summary_line(profile)}　｜　按「专业 {WEIGHTS['major']:.0%} + 已有基础 {WEIGHTS['knowledge']:.0%} + 学历 {WEIGHTS['education']:.0%} + 兴趣 {WEIGHTS['interest']:.0%}」计算，仅供参考。")

    k1, k2 = st.columns(2)
    k1.metric("最推荐方向", f"{top['icon']} {top['name']}")
    k2.metric("综合匹配度", f"{top['total_score']:.1f}%")

    st.markdown("### 🥇 你的第一推荐")
    with st.container(border=True):
        c1, c2 = st.columns([4, 1.4])
        with c1:
            st.markdown(f"## {top['icon']} {top['name']}")
            st.markdown(f"*{top['tagline']}*")
            st.write(top["description"])
            st.markdown(f"**典型岗位**：{' / '.join(top['entry_roles'])}")
            st.markdown(f"**学历门槛**：{top['min_education']}")
            st.markdown(f"**推荐等级**：{match_level(top['total_score'])}　　**核心技能缺口**：{len(top['missing_skills'])} 项")
            st.markdown("**为什么推荐**：" + "；".join(top["reasons"]))
        with c2:
            if st.button("看这个方向的学习路线 →", key="top_route", width="stretch"):
                set_selected_direction(top["id"])
                st.session_state["cc_flow_direction_chosen"] = True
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
                        st.session_state["cc_flow_direction_chosen"] = True
                        st.switch_page("pages/3_学习路线.py")
                with b2:
                    st.caption(f"典型岗位：{' / '.join(r['entry_roles'])} ｜ 最低学历：{r['min_education']}")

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
        _rank_view = st.segmented_control(
            "展示方式",
            options=["🏆 卡片 · Top 20", "📋 完整表格 · 300 条"],
            default="🏆 卡片 · Top 20",
            required=True,
            label_visibility="collapsed",
            key="direction_rank_view",
        ) or "🏆 卡片 · Top 20"
        if _rank_view.startswith("🏆"):
            st.caption("先看前 20 名主卡片；完整 300 条排行可切到右侧表格或下载 CSV。")
            for _r in results[:20]:
                with st.container(border=True):
                    _a, _b = st.columns([5.2, 1])
                    with _a:
                        st.markdown(f"**#{_r['rank']}　{_r['icon']} {html.escape(_r['name'])}**　·　{match_level(_r['total_score'])}")
                        st.caption(f"{_r['category']} · 核心技能：{'、'.join(_r['core_skills'][:4])} · 还缺：{'、'.join(_r['missing_skills'][:3]) or '无'}")
                    with _b:
                        st.markdown(f'<div style="text-align:right;font-size:1.55rem;font-weight:800;color:#4f46e5">{_r["total_score"]:.1f}%</div>', unsafe_allow_html=True)
                    st.progress(min(1.0, _r["total_score"] / 100))
        else:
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
    st.page_link("pages/3_学习路线.py", label="🗺️ 下一步：查看路线与周计划 →")
else:
    majors = load_majors()
    directions = load_directions()
    names = {m["id"]: m["name"] for m in majors}
    maj_index = next((i for i, m in enumerate(majors) if m["id"] == "cs"), 0)

    st.markdown("### 🕸️ 专业方向图谱")
    st.caption("从专业看方向：这个专业最适合去哪？适配分数来自内置的「专业—方向适配矩阵」，是启发式参考。")
    st.caption("这里展示 40 个有详细画像的本科专业；想查 1026 个专业全量目录（本科 845 + 硕士 181）与国家职业分类大典，请去「专业与职业百科」。")
    st.page_link("pages/8_专业大全.py", label="📖 查看专业与职业百科（1026 专业 + 1639 职业） →")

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
    st.info("不知道从哪看起？先到「个人画像」填 30 秒，然后回到「🎯 为我推荐」看按你情况排名前 5 的方向。")
