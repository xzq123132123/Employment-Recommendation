"""公共模块：数据加载与侧边栏筛选，供所有页面复用"""

import streamlit as st
import pandas as pd
import os
import sys

# 确保项目根目录在 sys.path 中
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from utils.data_loader import load_raw_data
from utils.data_cleaner import clean_data


@st.cache_data
def load_data() -> pd.DataFrame:
    """加载并清洗数据，带缓存。所有页面共用此函数。"""
    df = load_raw_data()
    if df.empty:
        return df
    return clean_data(df)


def render_sidebar(df: pd.DataFrame, show_salary: bool = True, show_date: bool = False) -> pd.DataFrame:
    """
    渲染侧边栏筛选组件，返回筛选后的 DataFrame。

    参数:
        df: 原始数据（清洗后）
        show_salary: 是否显示薪资滑块
        show_date: 是否显示日期筛选

    返回:
        筛选后的 DataFrame
    """
    st.sidebar.markdown("## 📊 数据筛选")
    st.sidebar.caption("选择筛选条件，缩小分析范围")

    # ── 基础筛选 ──
    with st.sidebar.expander("🏷️ 行业与方向", expanded=True):
        industry_categories = ["全部"] + sorted(df["industry_category"].dropna().unique().tolist())
        sel_category = st.selectbox("行业大类", industry_categories)

        directions = ["全部"] + sorted(df["job_direction"].dropna().unique().tolist())
        sel_direction = st.selectbox("岗位方向", directions)

    # ── 地域筛选 ──
    with st.sidebar.expander("🏙️ 地域", expanded=True):
        cities = ["全部"] + sorted(df["city"].dropna().unique().tolist())
        sel_city = st.selectbox("城市", cities)

    # ── 个人条件 ──
    with st.sidebar.expander("👤 个人条件", expanded=False):
        experiences = ["全部"] + sorted(df["experience"].dropna().unique().tolist())
        sel_experience = st.selectbox("经验要求", experiences)

        educations = ["全部"] + sorted(df["education"].dropna().unique().tolist())
        sel_education = st.selectbox("学历要求", educations)

    # ── 薪资与时间 ──
    sel_salary = None
    sel_date = None
    salary_col = "salary_avg"

    need_salary_expander = show_salary or show_date
    if need_salary_expander:
        with st.sidebar.expander("💰 薪资与时间", expanded=False):
            if show_salary and salary_col in df.columns and df[salary_col].notna().any():
                s_min = int(df[salary_col].min())
                s_max = int(df[salary_col].max())
                sel_salary = st.slider("月薪区间（元）", s_min, s_max, (s_min, s_max))

            if show_date and "publish_time" in df.columns and df["publish_time"].notna().any():
                date_min = df["publish_time"].min().date()
                date_max = df["publish_time"].max().date()
                sel_date = st.date_input("发布时间范围", (date_min, date_max))

    # ── 应用筛选 ──
    st.sidebar.markdown("---")

    filtered = df.copy()
    active_filters = []

    if sel_category != "全部":
        filtered = filtered[filtered["industry_category"] == sel_category]
        active_filters.append(f"行业: {sel_category}")
    if sel_city != "全部":
        filtered = filtered[filtered["city"] == sel_city]
        active_filters.append(f"城市: {sel_city}")
    if sel_direction != "全部":
        filtered = filtered[filtered["job_direction"] == sel_direction]
        active_filters.append(f"方向: {sel_direction}")
    if sel_experience != "全部":
        filtered = filtered[filtered["experience"] == sel_experience]
        active_filters.append(f"经验: {sel_experience}")
    if sel_education != "全部":
        filtered = filtered[filtered["education"] == sel_education]
        active_filters.append(f"学历: {sel_education}")

    if sel_salary and salary_col in filtered.columns:
        filtered = filtered[
            (filtered[salary_col] >= sel_salary[0])
            & (filtered[salary_col] <= sel_salary[1])
        ]
        active_filters.append(f"薪资: {sel_salary[0]//1000}K-{sel_salary[1]//1000}K")

    if sel_date and len(sel_date) == 2 and "publish_time" in filtered.columns:
        filtered = filtered[
            (filtered["publish_time"].dt.date >= sel_date[0])
            & (filtered["publish_time"].dt.date <= sel_date[1])
        ]
        active_filters.append(f"日期: {sel_date[0]}~{sel_date[1]}")

    # 显示筛选状态
    if active_filters:
        st.sidebar.markdown("**当前筛选：**")
        for f in active_filters:
            st.sidebar.markdown(f"- {f}")
    else:
        st.sidebar.markdown("*未设置筛选条件，显示全部数据*")

    st.sidebar.markdown(
        f'<div class="filter-count">匹配 {len(filtered)} / {len(df)} 条</div>',
        unsafe_allow_html=True,
    )

    return filtered
