# -*- coding: utf-8 -*-
"""专业与职业百科：教育部 1026 专业目录（本+硕）+ 国家职业分类大典 1639 职业。"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.data import (
    load_directions,
    load_graduate_catalog,
    load_major_catalog,
    load_majors,
    load_occupation_catalog,
)
from compass.state import get_profile, save_profile
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("专业与职业百科", "📖")
sidebar_profile()

bachelor = load_major_catalog()
graduate = load_graduate_catalog()
occupations = load_occupation_catalog()

compact_header(
    "CAREER COMPASS · 专业与职业百科",
    "专业与职业百科",
    "一站式检索教育部 1026 个本/硕专业目录与 1,639 个国家职业分类；在专业目录里搜到你的专业后可直接一键设为个人画像专业。",
    [f"🎓 本科 {len(bachelor)} + 硕士 {len(graduate)}", f"📖 国家职业 {len(occupations):,} 个"],
)

view = st.segmented_control(
    "选择百科目录",
    options=["🎓 专业大全 (1026)", "📖 职业大全 (1639)"],
    default="🎓 专业大全 (1026)",
    required=True,
    label_visibility="collapsed",
    key="encyclopedia_view",
) or "🎓 专业大全 (1026)"

if view.startswith("🎓"):
    df = pd.DataFrame([{**m, "层次": "本科"} for m in bachelor] + [{**m, "层次": "硕士"} for m in graduate])
    df = df.reset_index(drop=True)
    df["序号"] = df.index + 1

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("专业总数", f"{len(df)} 个")
    m2.metric("本科专业", f"{len(bachelor)} 种")
    m3.metric("硕士学科专业", f"{len(graduate)} 个")
    m4.metric("硕士专业学位", f"{sum(1 for x in graduate if x.get('degree_type') == '专业学位')} 个")

    st.markdown("### 🔎 搜索 / 筛选专业")
    q = st.text_input("搜专业名称、专业代码或专业类", placeholder="例如：计算机、金融、人工智能、电子信息…", key="enc_major_q")
    d1, d2, d3 = st.columns(3)
    with d1:
        disciplines = ["全部"] + sorted(df["discipline"].dropna().unique().tolist())
        sel_disc = st.selectbox("学科门类", disciplines, key="enc_major_disc")
    with d2:
        pool = df[df["discipline"] == sel_disc] if sel_disc != "全部" else df
        classes = ["全部"] + sorted(pool["major_class"].dropna().unique().tolist())
        sel_class = st.selectbox("专业类 / 类别", classes, key="enc_major_cls")
    with d3:
        sel_level = st.selectbox("层次", ["全部", "本科", "硕士"], index=0, key="enc_major_lvl")

    filtered = df.copy()
    if q.strip():
        qq = q.strip().lower()
        filtered = filtered[
            filtered["name"].str.contains(qq, case=False, na=False)
            | filtered["code"].str.contains(qq, case=False, na=False)
            | filtered["major_class"].str.contains(qq, case=False, na=False)
        ]
    if sel_disc != "全部":
        filtered = filtered[filtered["discipline"] == sel_disc]
    if sel_class != "全部":
        filtered = filtered[filtered["major_class"] == sel_class]
    if sel_level != "全部":
        filtered = filtered[filtered["层次"] == sel_level]

    st.markdown(f"**筛选结果：{len(filtered)} / {len(df)} 个专业**")
    shown = filtered.head(50)
    if len(filtered) > 50:
        st.caption(f"共 {len(filtered)} 条，默认只显示前 50 条；用上面的搜索或筛选缩小范围。")
    show = shown[["序号", "code", "name", "major_class", "discipline", "层次"]].rename(
        columns={"序号": "序号", "code": "专业代码", "name": "专业名称", "major_class": "专业类 / 类别", "discipline": "学科门类", "层次": "层次"}
    )
    show["详细画像"] = shown["detailed"].map({True: "✅", False: ""}).values
    st.dataframe(show, width="stretch", hide_index=True, height=460)

    # 快捷联动：一键把搜到的专业设为个人画像专业
    if not shown.empty:
        with st.container(border=True):
            st.markdown("#### ✨ 快捷联动：把搜到的专业设为我的专业")
            pick_map = {row["id"]: f"{row['name']}（{row['层次']} · {row['major_class']}）" for _, row in shown.iterrows()}
            pc1, pc2 = st.columns([3, 1.3])
            with pc1:
                picked_mid = st.selectbox(
                    "选择要应用的专业",
                    options=list(pick_map),
                    format_func=lambda x: pick_map[x],
                    label_visibility="collapsed",
                    key="enc_pick_major_id",
                )
            with pc2:
                if st.button("✅ 设为我的专业", type="primary", width="stretch", key="enc_apply_major_btn"):
                    p = get_profile()
                    p["major_id"] = picked_mid
                    picked_row = shown[shown["id"] == picked_mid].iloc[0]
                    if picked_row["层次"] == "硕士" and p.get("education") in ("大专", "本科"):
                        p["education"] = "硕士"
                    save_profile(p)
                    st.session_state["cc_flow_profile_saved"] = True
                    st.success(f"已将个人画像专业更新为「{picked_row['name']}」，去方向探索即可看到新推荐！")
                    st.rerun()

    st.markdown("### 📊 学科门类分布")
    cnt = df.groupby(["discipline", "层次"]).size().reset_index(name="专业数量").sort_values("专业数量")
    fig = px.bar(
        cnt, x="专业数量", y="discipline", color="层次", orientation="h", text="专业数量",
        color_discrete_sequence=["#6366f1", "#10b981"],
    )
    fig.update_layout(height=440, margin=dict(l=0, r=20, t=10, b=0), yaxis_title=None)
    st.plotly_chart(fig, width="stretch")

    deep = sorted({m["name"] for m in load_majors()} & set(df[df["层次"] == "本科"]["name"]))
    st.caption(f"其中 {len(deep)} 个本科专业已有专属「详细画像」：{'、'.join(deep[:15])}{'…' if len(deep) > 15 else ''}")
else:
    df = pd.DataFrame(occupations)

    m1, m2, m3 = st.columns([1, 1, 1.4])
    m1.metric("细类职业", f"{len(df):,} 个")
    m2.metric("职业大类", f"{df['group_code'].nunique()} 个")
    top_group = df["group_name"].value_counts().index[0]
    short = {
        "生产制造及有关人员": "生产制造",
        "社会生产服务和生活服务人员": "生活服务",
        "专业技术人员": "专业技术人员",
        "农、林、牧、渔业生产及辅助人员": "农林牧渔",
        "办事人员和有关人员": "办事人员",
        "党的机关、国家机关、群众团体和社会组织、企事业单位负责人": "党政机关",
    }
    m3.metric("最多的大类", short.get(top_group, top_group))

    q = st.text_input("🔍 搜索职业名称或职业编码", placeholder="例如：算法、教师、会计、2-02…", key="enc_occ_q")
    groups = df.drop_duplicates("group_code").sort_values("group_code")[["group_code", "group_name"]].values.tolist()
    group_labels = {c: f"{c} · {n}" for c, n in groups}
    sel_group = st.selectbox(
        "职业大类",
        ["全部"] + list(group_labels),
        format_func=lambda x: "全部大类" if x == "全部" else group_labels[x],
        key="enc_occ_group",
    )

    filtered = df.copy()
    if q.strip():
        qq = q.strip().lower()
        filtered = filtered[
            filtered["name"].str.contains(qq, case=False, na=False)
            | filtered["code"].str.contains(qq, case=False, na=False)
        ]
    if sel_group != "全部":
        filtered = filtered[filtered["group_code"] == sel_group]

    st.markdown(f"**筛选结果：{len(filtered):,} / {len(df):,} 个职业**")
    shown = filtered.head(50)
    if len(filtered) > 50:
        st.caption(f"共 {len(filtered):,} 条，默认只显示前 50 条；用上面的搜索或筛选缩小范围。")
    show = shown.rename(columns={"code": "职业编码", "name": "职业名称", "group_name": "职业大类"})[["职业编码", "职业名称", "职业大类"]]
    st.dataframe(show, width="stretch", hide_index=True, height=480)

    st.markdown("### 📊 8 个职业大类分布")
    cnt = df.groupby(["group_code", "group_name"]).size().reset_index(name="职业数量").sort_values("职业数量")
    cnt["label"] = cnt["group_code"] + " · " + cnt["group_name"]
    fig = px.bar(cnt, x="职业数量", y="label", orientation="h", text="职业数量", color="职业数量", color_continuous_scale="Purples")
    fig.update_layout(height=360, margin=dict(l=0, r=20, t=10, b=0), coloraxis_showscale=False, yaxis_title=None)
    st.plotly_chart(fig, width="stretch")

    st.info(
        f"「职业大全」是《中华人民共和国职业分类大典（2022年版）》全量目录。Career Compass 的 {len(load_directions())} 个"
        "「精选就业方向」是从中提炼、支持四维打分与学习路线的方向。"
    )
    st.page_link("pages/2_就业方向推荐.py", label="🧭 去「方向探索」看 300 个精选就业方向匹配 →")
