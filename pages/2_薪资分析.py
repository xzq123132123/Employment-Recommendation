"""薪资分析页面"""

import streamlit as st
import pandas as pd
import plotly.express as px
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.sidebar import load_data, render_sidebar

st.set_page_config(page_title="薪资分析 - Career Radar", page_icon="💰", layout="wide")

css_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "style.css")
if os.path.exists(css_path):
    with open(css_path, encoding="utf-8") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

CHART_HEIGHT = 380
CHART_MARGIN = dict(l=0, r=0, t=30, b=0)


def main():
    st.markdown("# 💰 薪资分析")
    st.markdown(
        '<div class="page-desc">多维度薪资对比：城市、经验、学历、岗位方向，发现薪资规律与高薪机会。</div>',
        unsafe_allow_html=True,
    )

    df = load_data()
    if df.empty:
        st.warning("⚠️ 未找到数据文件")
        st.stop()

    filtered = render_sidebar(df, show_salary=True)

    if filtered.empty:
        st.info("🔍 当前筛选条件下没有匹配的岗位数据，请调整侧边栏筛选条件。")
        st.stop()

    salary_col = "salary_avg"
    if salary_col not in filtered.columns or filtered[salary_col].notna().sum() == 0:
        st.info("📊 暂无可用薪资数据")
        st.stop()

    sal_df = filtered[filtered[salary_col].notna()].copy()

    if sal_df.empty:
        st.info("📊 当前筛选条件下无有效薪资数据")
        st.stop()

    # ── 薪资概况 ──
    st.markdown("### 薪资概况")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("平均月薪", f"¥{int(sal_df[salary_col].mean()):,}")
    with col2:
        st.metric("薪资中位数", f"¥{int(sal_df[salary_col].median()):,}")
    with col3:
        st.metric("最高月薪", f"¥{int(sal_df[salary_col].max()):,}")
    with col4:
        st.metric("最低月薪", f"¥{int(sal_df[salary_col].min()):,}")

    st.markdown("---")

    # ── 对比图表 ──
    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("#### 各城市平均薪资")
        city_salary = sal_df.groupby("city")[salary_col].mean().sort_values(ascending=True).tail(10)
        if not city_salary.empty:
            fig = px.bar(
                x=city_salary.values, y=city_salary.index, orientation="h",
                labels={"x": "平均月薪（元）", "y": "城市"},
                color=city_salary.values, color_continuous_scale="Oranges",
            )
            fig.update_layout(showlegend=False, yaxis=dict(autorange="reversed"), height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无数据")

    with col_right:
        st.markdown("#### 各经验段平均薪资")
        exp_salary = sal_df.groupby("experience")[salary_col].mean().sort_values(ascending=True)
        if not exp_salary.empty:
            fig = px.bar(
                x=exp_salary.values, y=exp_salary.index, orientation="h",
                labels={"x": "平均月薪（元）", "y": "经验要求"},
                color=exp_salary.values, color_continuous_scale="Greens",
            )
            fig.update_layout(showlegend=False, yaxis=dict(autorange="reversed"), height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无数据")

    col_left2, col_right2 = st.columns(2)

    with col_left2:
        st.markdown("#### 各学历平均薪资")
        edu_salary = sal_df.groupby("education")[salary_col].mean().sort_values(ascending=True)
        if not edu_salary.empty:
            fig = px.bar(
                x=edu_salary.values, y=edu_salary.index, orientation="h",
                labels={"x": "平均月薪（元）", "y": "学历要求"},
                color=edu_salary.values, color_continuous_scale="Purples",
            )
            fig.update_layout(showlegend=False, yaxis=dict(autorange="reversed"), height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无数据")

    with col_right2:
        st.markdown("#### 各行业平均薪资")
        industry_salary = sal_df.groupby("industry_category")[salary_col].mean().sort_values(ascending=True)
        if not industry_salary.empty:
            fig = px.bar(
                x=industry_salary.values, y=industry_salary.index, orientation="h",
                labels={"x": "平均月薪（元）", "y": "行业大类"},
                color=industry_salary.values, color_continuous_scale="Blues",
            )
            fig.update_layout(showlegend=False, yaxis=dict(autorange="reversed"), height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无数据")

    st.markdown("---")

    col_left3, col_right3 = st.columns(2)

    with col_left3:
        st.markdown("#### 薪资区间分布")
        bins = [0, 10000, 20000, 30000, 40000, 50000, 60000, 80000, 200000]
        labels = ["<10K", "10-20K", "20-30K", "30-40K", "40-50K", "50-60K", "60-80K", "80K+"]
        sal_df["salary_range"] = pd.cut(sal_df[salary_col], bins=bins, labels=labels, right=False)
        range_counts = sal_df["salary_range"].value_counts().sort_index()
        fig = px.bar(
            x=range_counts.index.astype(str), y=range_counts.values,
            labels={"x": "薪资区间", "y": "岗位数"},
            color=range_counts.values, color_continuous_scale="Viridis",
        )
        fig.update_layout(showlegend=False, height=CHART_HEIGHT, margin=CHART_MARGIN)
        st.plotly_chart(fig, use_container_width=True)

    with col_right3:
        st.markdown("#### 热门方向薪资箱线图 Top10")
        top_directions = sal_df["job_direction"].value_counts().head(10).index.tolist()
        box_df = sal_df[sal_df["job_direction"].isin(top_directions)]
        fig = px.box(
            box_df, x="job_direction", y=salary_col,
            labels={"job_direction": "岗位方向", salary_col: "月薪（元）"},
            color="job_direction",
        )
        fig.update_layout(showlegend=False, xaxis_tickangle=-45, height=CHART_HEIGHT, margin=CHART_MARGIN)
        st.plotly_chart(fig, use_container_width=True)

    # 高薪岗位 Top10
    st.markdown("#### 高薪岗位 Top10")
    top10 = sal_df.nlargest(10, salary_col)
    display_cols = ["job_title", "company", "city", "salary", "experience", "education", "job_direction"]
    available_cols = [c for c in display_cols if c in top10.columns]
    show_df = top10[available_cols].copy()
    show_df.columns = ["岗位名称", "公司", "城市", "薪资", "经验", "学历", "方向"]
    st.dataframe(show_df, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.caption("Career Radar v1.0 | 数据仅供学习参考")


if __name__ == "__main__":
    main()
