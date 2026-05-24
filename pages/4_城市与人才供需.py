"""城市与人才供需页面"""

import streamlit as st
import pandas as pd
import plotly.express as px
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.sidebar import load_data, render_sidebar

st.set_page_config(page_title="城市与人才供需 - Career Radar", page_icon="🏙️", layout="wide")

css_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "style.css")
if os.path.exists(css_path):
    with open(css_path, encoding="utf-8") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

CHART_HEIGHT = 380
CHART_MARGIN = dict(l=0, r=0, t=30, b=0)


def main():
    st.markdown("# 🏙️ 城市与人才供需分析")
    st.markdown(
        '<div class="page-desc">城市岗位分布、薪资水平、人才供需结构：学历与经验要求全景分析。</div>',
        unsafe_allow_html=True,
    )

    df = load_data()
    if df.empty:
        st.warning("⚠️ 未找到数据文件")
        st.stop()

    filtered = render_sidebar(df, show_salary=False)

    if filtered.empty:
        st.info("🔍 当前筛选条件下没有匹配的岗位数据，请调整侧边栏筛选条件。")
        st.stop()

    salary_col = "salary_avg"

    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("### 城市岗位数量排行")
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
        st.markdown("### 城市平均薪资排行")
        if salary_col in filtered.columns and filtered[salary_col].notna().any():
            city_salary = filtered.groupby("city")[salary_col].mean().sort_values(ascending=True).tail(10)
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
        else:
            st.info("暂无薪资数据")

    st.markdown("---")

    # 城市-岗位方向热力图
    st.markdown("### 城市-岗位方向热力图")
    top_cities = filtered["city"].value_counts().head(8).index.tolist()
    top_directions = filtered["job_direction"].value_counts().head(10).index.tolist()
    heatmap_df = filtered[(filtered["city"].isin(top_cities)) & (filtered["job_direction"].isin(top_directions))]
    if not heatmap_df.empty:
        cross = pd.crosstab(heatmap_df["city"], heatmap_df["job_direction"])
        if not cross.empty:
            fig = px.imshow(
                cross.values, x=cross.columns.tolist(), y=cross.index.tolist(),
                labels={"x": "岗位方向", "y": "城市", "color": "岗位数"},
                color_continuous_scale="YlOrRd", aspect="auto",
            )
            fig.update_layout(height=CHART_HEIGHT + 50, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无足够数据生成热力图")
    else:
        st.info("暂无足够数据生成热力图")

    st.markdown("---")

    col_left2, col_right2 = st.columns(2)

    with col_left2:
        st.markdown("### 学历要求分布")
        edu_counts = filtered["education"].value_counts()
        if not edu_counts.empty:
            fig = px.pie(
                values=edu_counts.values, names=edu_counts.index,
                hole=0.45, color_discrete_sequence=px.colors.qualitative.Pastel,
            )
            fig.update_traces(textposition="inside", textinfo="percent+label")
            fig.update_layout(height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无学历数据")

    with col_right2:
        st.markdown("### 经验要求分布")
        exp_counts = filtered["experience"].value_counts()
        if not exp_counts.empty:
            fig = px.pie(
                values=exp_counts.values, names=exp_counts.index,
                hole=0.45, color_discrete_sequence=px.colors.qualitative.Set3,
            )
            fig.update_traces(textposition="inside", textinfo="percent+label")
            fig.update_layout(height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无经验数据")

    st.markdown("---")

    # 各城市热门岗位方向
    st.markdown("### 各城市热门岗位方向")
    city_options = sorted(filtered["city"].dropna().unique().tolist())
    if city_options:
        selected_city = st.selectbox("选择城市", city_options)
        city_df = filtered[filtered["city"] == selected_city]
        if not city_df.empty:
            dir_counts = city_df["job_direction"].value_counts().head(10)
            fig = px.bar(
                x=dir_counts.index, y=dir_counts.values,
                labels={"x": "岗位方向", "y": "岗位数"},
                color=dir_counts.values, color_continuous_scale="Tealgrn",
            )
            fig.update_layout(xaxis_tickangle=-45, showlegend=False, height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info(f"该城市暂无岗位数据")
    else:
        st.info("暂无城市数据")

    st.markdown("---")
    st.caption("Career Radar v1.0 | 数据仅供学习参考")


if __name__ == "__main__":
    main()
