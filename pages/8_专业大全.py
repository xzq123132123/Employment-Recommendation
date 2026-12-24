# -*- coding: utf-8 -*-
"""专业大全：教育部《普通高等学校本科专业目录（2025年）》全量 845 个本科专业。"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.data import load_major_catalog, load_majors
from compass.ui import page_setup, sidebar_profile

page_setup("专业大全", "🎓")
sidebar_profile()

catalog = load_major_catalog()
df = pd.DataFrame(catalog)

st.markdown("# 🎓 专业大全")
st.caption("数据来源：教育部《普通高等学校本科专业目录（2025年）》— 12 个学科门类、93 个专业类、845 种本科专业。")

m1, m2, m3 = st.columns(3)
m1.metric("本科专业", f"{len(df)} 种")
m2.metric("专业类", f"{df['major_class'].nunique()} 个")
m3.metric("学科门类", f"{df['discipline'].nunique()} 个")

st.markdown("### 🔎 搜索 / 筛选")
q = st.text_input("搜专业名称、专业代码或专业类", placeholder="例如：计算机、金融、人工智能…")
d1, d2 = st.columns(2)
with d1:
    disciplines = ["全部"] + df["discipline"].drop_duplicates().tolist()
    sel_disc = st.selectbox("学科门类", disciplines)
with d2:
    if sel_disc != "全部":
        classes = ["全部"] + sorted(df[df["discipline"] == sel_disc]["major_class"].dropna().unique().tolist())
    else:
        classes = ["全部"] + sorted(df["major_class"].dropna().unique().tolist())
    sel_class = st.selectbox("专业类", classes)

view = df.copy()
if q.strip():
    qq = q.strip().lower()
    view = view[view["name"].str.contains(qq, case=False, na=False) | view["code"].str.contains(qq, case=False, na=False) | view["major_class"].str.contains(qq, case=False, na=False)]
if sel_disc != "全部":
    view = view[view["discipline"] == sel_disc]
if sel_class != "全部":
    view = view[view["major_class"] == sel_class]

st.markdown(f"**筛选结果：{len(view)} / {len(df)} 个专业**")
shown = view.head(50)
if len(view) > 50:
    st.caption(f"共 {len(view)} 条，默认只显示前 50 条；用上面的搜索或筛选缩小范围。")
show = shown[["no", "code", "name", "major_class", "discipline"]].rename(
    columns={"no": "序号", "code": "专业代码", "name": "专业名称", "major_class": "专业类", "discipline": "学科门类"}
)
show["详细画像"] = shown["detailed"].map({True: "✅", False: ""}).values
st.dataframe(show, width="stretch", hide_index=True, height=520)

st.markdown("### 📊 学科门类分布")
cnt = df.groupby("discipline").size().reset_index(name="专业数量").sort_values("专业数量")
fig = px.bar(cnt, x="专业数量", y="discipline", orientation="h", text="专业数量", color="专业数量", color_continuous_scale="Blues")
fig.update_layout(height=420, margin=dict(l=0, r=20, t=10, b=0), coloraxis_showscale=False, yaxis_title=None)
st.plotly_chart(fig, width="stretch")

deep = sorted({m["name"] for m in load_majors()} & set(df["name"]))
st.success(f"其中 {len(deep)} 个专业已有「详细画像」（适配方向 + 学习路线）：{'、'.join(deep[:15])}{'…' if len(deep) > 15 else ''}")
st.caption("专业大全用于查全量专业目录；在「个人画像」中全部 845 个专业均可选（其中 40 个有详细画像，其余按所属专业类给出启发式方向适配评分）。")
