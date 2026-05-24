"""岗位市场总览页面"""

import streamlit as st
import pandas as pd
import plotly.express as px
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.sidebar import load_data, render_sidebar

st.set_page_config(page_title="岗位市场总览 - Career Radar", page_icon="📊", layout="wide")

# 加载全局 CSS
css_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "style.css")
if os.path.exists(css_path):
    with open(css_path, encoding="utf-8") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

CHART_HEIGHT = 380
CHART_MARGIN = dict(l=0, r=0, t=30, b=0)


def main():
    st.markdown("# 📊 岗位市场总览")
    st.markdown(
        '<div class="page-desc">总览岗位市场全貌：核心指标、热门城市、岗位方向分布、技能需求趋势。</div>',
        unsafe_allow_html=True,
    )

    df = load_data()
    if df.empty:
        st.warning("⚠️ 未找到数据文件，请将数据放置于 `data/sample_jobs.csv`")
        st.stop()

    filtered = render_sidebar(df, show_salary=True, show_date=True)

    if filtered.empty:
        st.info("🔍 当前筛选条件下没有匹配的岗位数据，请调整侧边栏筛选条件。")
        st.stop()

    salary_col = "salary_avg"

    # ── KPI 指标 ──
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

    # ── 图表区域 ──
    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("#### 热门城市 Top10")
        city_counts = filtered["city"].value_counts().head(10)
        if not city_counts.empty:
            fig = px.bar(
                x=city_counts.values, y=city_counts.index, orientation="h",
                labels={"x": "岗位数", "y": "城市"},
                color=city_counts.values, color_continuous_scale="Blues",
            )
            fig.update_layout(showlegend=False, yaxis=dict(autorange="reversed"), height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无数据")

    with col_right:
        st.markdown("#### 行业大类分布")
        industry_counts = filtered["industry_category"].value_counts()
        if not industry_counts.empty:
            fig = px.pie(
                values=industry_counts.values, names=industry_counts.index,
                hole=0.45, color_discrete_sequence=px.colors.qualitative.Set2,
            )
            fig.update_traces(textposition="inside", textinfo="percent+label")
            fig.update_layout(height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无数据")

    # 岗位数量趋势图
    if "publish_time" in filtered.columns and filtered["publish_time"].notna().any():
        st.markdown("#### 岗位发布时间趋势")
        trend = filtered.copy()
        trend["date"] = trend["publish_time"].dt.date
        trend_counts = trend.groupby("date").size().reset_index(name="岗位数")
        fig = px.line(trend_counts, x="date", y="岗位数", labels={"date": "日期", "岗位数": "岗位数量"})
        fig.update_traces(line_color="#3182ce", line_width=2.5)
        fig.update_layout(height=CHART_HEIGHT, margin=CHART_MARGIN)
        st.plotly_chart(fig, use_container_width=True)

    col_left2, col_right2 = st.columns(2)

    # 行业薪资对比
    with col_left2:
        st.markdown("#### 行业薪资对比")
        if salary_col in filtered.columns and filtered[salary_col].notna().any():
            industry_salary = filtered.groupby("industry_category")[salary_col].mean().sort_values(ascending=False)
            if not industry_salary.empty:
                fig = px.bar(
                    x=industry_salary.index, y=industry_salary.values,
                    labels={"x": "行业大类", "y": "平均月薪（元）"},
                    color=industry_salary.values, color_continuous_scale="Oranges",
                )
                fig.update_layout(showlegend=False, xaxis_tickangle=-30, height=CHART_HEIGHT, margin=CHART_MARGIN)
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无薪资数据")

    # 热门岗位方向 Top10
    with col_right2:
        st.markdown("#### 热门岗位方向 Top10")
        direction_counts = filtered["job_direction"].value_counts().head(10)
        if not direction_counts.empty:
            fig = px.bar(
                x=direction_counts.values, y=direction_counts.index, orientation="h",
                labels={"x": "岗位数", "y": "岗位方向"},
                color=direction_counts.values, color_continuous_scale="Purples",
            )
            fig.update_layout(showlegend=False, yaxis=dict(autorange="reversed"), height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无数据")

    st.markdown("---")

    col_left3, col_right3 = st.columns(2)

    # 热门技能
    with col_left3:
        st.markdown("#### 热门技能 Top15")
        if "skill_tags" in filtered.columns:
            all_skills = []
            for tags in filtered["skill_tags"]:
                if isinstance(tags, list):
                    all_skills.extend(tags)
                elif isinstance(tags, str):
                    all_skills.extend([s.strip() for s in tags.strip("[]").split(",") if s.strip()])
            if all_skills:
                skill_counts = pd.Series(all_skills).value_counts().head(15)
                fig = px.bar(
                    x=skill_counts.index, y=skill_counts.values,
                    labels={"x": "技能", "y": "出现次数"},
                    color=skill_counts.values, color_continuous_scale="Tealgrn",
                )
                fig.update_layout(showlegend=False, xaxis_tickangle=-45, height=CHART_HEIGHT, margin=CHART_MARGIN)
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("暂无技能数据")
        else:
            st.info("暂无技能数据")

    # 最新岗位表格
    with col_right3:
        st.markdown("#### 最新岗位列表")
        display_cols = ["job_title", "company", "city", "salary", "experience", "education", "job_direction"]
        available_cols = [c for c in display_cols if c in filtered.columns]
        show_df = filtered.sort_values("publish_time", ascending=False).head(10)[available_cols]
        show_df.columns = ["岗位名称", "公司", "城市", "薪资", "经验", "学历", "方向"]
        st.dataframe(show_df, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.caption("Career Radar v1.0 | 数据仅供学习参考")


if __name__ == "__main__":
    main()
