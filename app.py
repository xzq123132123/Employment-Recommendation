"""Career Radar：岗位市场分析与求职辅助平台 - 主入口"""

import streamlit as st
import pandas as pd
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils.sidebar import load_data, render_sidebar


# ── 页面配置 ──────────────────────────────────────────────
st.set_page_config(
    page_title="Career Radar - 岗位市场分析平台",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── 加载自定义 CSS ──────────────────────────────────────────
css_path = os.path.join(os.path.dirname(__file__), "assets", "style.css")
if os.path.exists(css_path):
    with open(css_path, encoding="utf-8") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


def main():
    # ── Hero 区域 ──────────────────────────────────────
    st.markdown(
        """
        <div class="hero-container">
            <h1>Career Radar</h1>
            <p>岗位市场分析与求职辅助平台 — 数据驱动的职业决策工具</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 加载数据
    df = load_data()

    if df.empty:
        st.warning("⚠️ 未找到数据文件，请将数据放置于 `data/sample_jobs.csv`")
        st.stop()

    filtered = render_sidebar(df, show_salary=True, show_date=True)

    # ── 筛选结果计数 ──────────────────────────────────────
    total = len(df)
    filtered_count = len(filtered)
    if filtered_count < total:
        st.markdown(
            f'<div class="filter-count">筛选结果：{filtered_count} / {total} 个岗位</div>',
            unsafe_allow_html=True,
        )

    if filtered.empty:
        st.info("🔍 当前筛选条件下没有匹配的岗位数据，请调整侧边栏筛选条件。")
        st.stop()

    salary_col = "salary_avg"

    # ── KPI 指标卡片 ──────────────────────────────────────
    st.markdown("### 核心指标")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("总岗位数", f"{len(filtered)} 个")
    with col2:
        if salary_col in filtered.columns and filtered[salary_col].notna().any():
            st.metric("平均月薪", f"¥{int(filtered[salary_col].mean()):,}")
        else:
            st.metric("平均月薪", "暂无数据")
    with col3:
        if salary_col in filtered.columns and filtered[salary_col].notna().any():
            st.metric("薪资中位数", f"¥{int(filtered[salary_col].median()):,}")
        else:
            st.metric("薪资中位数", "暂无数据")
    with col4:
        st.metric("覆盖城市", f"{filtered['city'].nunique()} 个")

    st.markdown("---")

    # ── 快捷导航卡片 ──────────────────────────────────────
    st.markdown("### 功能导航")

    nav_items = [
        ("📊", "岗位市场总览", "岗位数量、热门城市、方向分布、趋势图"),
        ("💰", "薪资分析", "各维度薪资对比、薪资分布、高薪岗位"),
        ("🛠️", "技能需求分析", "技能词云、高频技能、技能与薪资关系"),
        ("🏙️", "城市与人才供需", "城市排行、热力图、学历经验占比"),
        ("🎯", "岗位推荐系统", "输入技能偏好，智能匹配推荐岗位"),
        ("📄", "报告导出", "生成分析报告、下载清洗数据"),
    ]

    cols = st.columns(3)
    for i, (icon, title, desc) in enumerate(nav_items):
        with cols[i % 3]:
            st.markdown(
                f"""
                <div class="nav-card">
                    <div class="nav-icon">{icon}</div>
                    <div class="nav-title">{title}</div>
                    <div class="nav-desc">{desc}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("")

    # ── 快速概览图表 ──────────────────────────────────────
    st.markdown("---")
    st.markdown("### 快速概览")

    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("#### 热门城市 Top10")
        city_counts = filtered["city"].value_counts().head(10)
        if not city_counts.empty:
            import plotly.express as px
            fig = px.bar(
                x=city_counts.values, y=city_counts.index, orientation="h",
                labels={"x": "岗位数", "y": "城市"},
                color=city_counts.values, color_continuous_scale="Blues",
            )
            fig.update_layout(
                showlegend=False, yaxis=dict(autorange="reversed"),
                height=350, margin=dict(l=0, r=0, t=10, b=0),
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无数据")

    with col_right:
        st.markdown("#### 岗位方向分布")
        direction_counts = filtered["job_direction"].value_counts()
        if not direction_counts.empty:
            import plotly.express as px
            fig = px.pie(
                values=direction_counts.values, names=direction_counts.index,
                hole=0.45, color_discrete_sequence=px.colors.qualitative.Set2,
            )
            fig.update_traces(textposition="inside", textinfo="percent+label")
            fig.update_layout(height=350, margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无数据")

    # ── 最新岗位 ──────────────────────────────────────
    st.markdown("#### 最新岗位列表")
    display_cols = ["job_title", "company", "city", "salary", "experience", "education", "job_direction"]
    available_cols = [c for c in display_cols if c in filtered.columns]
    show_df = filtered.sort_values("publish_time", ascending=False).head(10)[available_cols]
    show_df.columns = ["岗位名称", "公司", "城市", "薪资", "经验", "学历", "方向"]
    st.dataframe(show_df, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.caption("Career Radar v1.0 | 数据仅供学习参考")


if __name__ == "__main__":
    page = st.navigation(
        [
            st.Page(main, title="首页", icon="🏠", default=True),
            st.Page("pages/1_岗位市场总览.py", title="岗位市场总览", icon="📊"),
            st.Page("pages/2_薪资分析.py", title="薪资分析", icon="💰"),
            st.Page("pages/3_技能需求分析.py", title="技能需求分析", icon="🛠️"),
            st.Page("pages/4_城市与人才供需.py", title="城市与人才供需", icon="🏙️"),
            st.Page("pages/5_岗位推荐系统.py", title="岗位推荐系统", icon="🎯"),
            st.Page("pages/6_报告导出.py", title="报告导出", icon="📄"),
        ]
    )
    page.run()
