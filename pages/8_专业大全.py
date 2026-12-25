# -*- coding: utf-8 -*-
"""专业大全：教育部本科专业目录 845 + 研究生教育学科专业目录 181。"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.data import load_graduate_catalog, load_major_catalog, load_majors
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("专业大全", "🎓")
sidebar_profile()

bachelor = load_major_catalog()
graduate = load_graduate_catalog()
df = pd.DataFrame([{**m, "层次": "本科"} for m in bachelor] + [{**m, "层次": "硕士"} for m in graduate])
df = df.reset_index(drop=True)
df["序号"] = df.index + 1

compact_header("CAREER COMPASS · 专业大全", "🎓 专业大全",
               "本科：教育部《普通高等学校本科专业目录（2025年）》12 个学科门类、93 个专业类、845 种本科专业；硕士：教育部《研究生教育学科专业目录（2022年）》14 个学科门类、181 个一级学科/专业学位类别。",
               ["📚 本科 845 + 硕士 181", "🔎 按层次 / 门类 / 类别筛选"])

m1, m2, m3, m4 = st.columns(4)
m1.metric("专业总数", f"{len(df)} 个")
m2.metric("本科专业", f"{len(bachelor)} 种")
m3.metric("硕士学科专业", f"{len(graduate)} 个")
m4.metric("硕士专业学位类别", f"{sum(1 for x in graduate if x.get('degree_type') == '专业学位')} 个")

st.markdown("### 🔎 搜索 / 筛选")
q = st.text_input("搜专业名称、专业代码或专业类", placeholder="例如：计算机、金融、人工智能、电子信息…")
d1, d2, d3 = st.columns(3)
with d1:
    disciplines = ["全部"] + sorted(df["discipline"].dropna().unique().tolist())
    sel_disc = st.selectbox("学科门类", disciplines)
with d2:
    pool = df[df["discipline"] == sel_disc] if sel_disc != "全部" else df
    classes = ["全部"] + sorted(pool["major_class"].dropna().unique().tolist())
    sel_class = st.selectbox("专业类 / 类别", classes)
with d3:
    sel_level = st.selectbox("层次", ["全部", "本科", "硕士"], index=0)

view = df.copy()
if q.strip():
    qq = q.strip().lower()
    view = view[view["name"].str.contains(qq, case=False, na=False) | view["code"].str.contains(qq, case=False, na=False) | view["major_class"].str.contains(qq, case=False, na=False)]
if sel_disc != "全部":
    view = view[view["discipline"] == sel_disc]
if sel_class != "全部":
    view = view[view["major_class"] == sel_class]
if sel_level != "全部":
    view = view[view["层次"] == sel_level]

st.markdown(f"**筛选结果：{len(view)} / {len(df)} 个专业**")
shown = view.head(50)
if len(view) > 50:
    st.caption(f"共 {len(view)} 条，默认只显示前 50 条；用上面的搜索或筛选缩小范围。")
show = shown[["序号", "code", "name", "major_class", "discipline", "层次"]].rename(
    columns={"序号": "序号", "code": "专业代码", "name": "专业名称", "major_class": "专业类 / 类别", "discipline": "学科门类", "层次": "层次"}
)
show["详细画像"] = shown["detailed"].map({True: "✅", False: ""}).values
st.dataframe(show, width="stretch", hide_index=True, height=520)

st.markdown("### 📊 学科门类分布")
cnt = df.groupby(["discipline", "层次"]).size().reset_index(name="专业数量").sort_values("专业数量")
fig = px.bar(cnt, x="专业数量", y="discipline", color="层次", orientation="h", text="专业数量",
             color_discrete_sequence=["#818cf8", "#34d399"])
fig.update_layout(height=460, margin=dict(l=0, r=20, t=10, b=0), yaxis_title=None)
st.plotly_chart(fig, width="stretch")

deep = sorted({m["name"] for m in load_majors()} & set(df[df["层次"] == "本科"]["name"]))
st.success(f"其中 {len(deep)} 个本科专业已有「详细画像」（适配方向 + 学习路线）：{'、'.join(deep[:15])}{'…' if len(deep) > 15 else ''}")
st.caption("在「个人画像」中全部本科 845 + 硕士 181 个专业均可选（其中 40 个本科专业有详细画像，其余按所属专业类/学科门类给出启发式方向适配评分）。")
