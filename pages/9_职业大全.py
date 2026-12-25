# -*- coding: utf-8 -*-
"""职业大全：《中华人民共和国职业分类大典（2022年版）》1,639 个细类职业检索。"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.data import load_directions, load_occupation_catalog
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("职业大全", "🧭")
sidebar_profile()

records = load_occupation_catalog()
df = pd.DataFrame(records)

compact_header("CAREER COMPASS · 职业大全", "🧭 职业大全",
               "数据来源：《中华人民共和国职业分类大典（2022年版）》— 8 个大类、1,639 个细类职业。这里全量收录，仅做检索参考。",
               ["📖 1,639 个细类职业", "🗂️ 8 个职业大类"])

m1, m2, m3 = st.columns([1, 1, 1.4])
m1.metric("细类职业", f"{len(df):,} 个")
m2.metric("职业大类", f"{df['group_code'].nunique()} 个")
top_group = df["group_name"].value_counts().index[0]
short = {"生产制造及有关人员": "生产制造", "社会生产服务和生活服务人员": "生活服务",
         "专业技术人员": "专业技术人员", "农、林、牧、渔业生产及辅助人员": "农林牧渔",
         "办事人员和有关人员": "办事人员", "党的机关、国家机关、群众团体和社会组织、企事业单位负责人": "党政机关"}
m3.metric("最多的大类", short.get(top_group, top_group), delta=None)

q = st.text_input("🔍 搜索职业名称或职业编码", placeholder="例如：算法、教师、会计、2-02…")
groups = df.drop_duplicates("group_code").sort_values("group_code")[["group_code", "group_name"]].values.tolist()
group_labels = {c: f"{c} · {n}" for c, n in groups}
sel_group = st.selectbox("职业大类", ["全部"] + list(group_labels), format_func=lambda x: "全部大类" if x == "全部" else group_labels[x])

view = df.copy()
if q.strip():
    qq = q.strip().lower()
    view = view[view["name"].str.contains(qq, case=False, na=False) | view["code"].str.contains(qq, case=False, na=False)]
if sel_group != "全部":
    view = view[view["group_code"] == sel_group]

st.markdown(f"**筛选结果：{len(view):,} / {len(df):,} 个职业**")
shown = view.head(50)
if len(view) > 50:
    st.caption(f"共 {len(view):,} 条，默认只显示前 50 条；用上面的搜索或筛选缩小范围。")
show = shown.rename(columns={"code": "职业编码", "name": "职业名称", "group_name": "职业大类"})[["职业编码", "职业名称", "职业大类"]]
st.dataframe(show, width="stretch", hide_index=True, height=520)

st.markdown("### 📊 8 个职业大类")
cnt = df.groupby(["group_code", "group_name"]).size().reset_index(name="职业数量").sort_values("职业数量")
cnt["label"] = cnt["group_code"] + " · " + cnt["group_name"]
fig = px.bar(cnt, x="职业数量", y="label", orientation="h", text="职业数量", color="职业数量", color_continuous_scale="Purples")
fig.update_layout(height=380, margin=dict(l=0, r=20, t=10, b=0), coloraxis_showscale=False, yaxis_title=None)
st.plotly_chart(fig, width="stretch")

st.info(f"「职业大全」是国家职业分类大典的全量目录（做检索用）。Career Compass 的 {len(load_directions())} 个「精选就业方向」是从中提炼、可做匹配评分和学习路线的方向，两者不是同一层概念。")
