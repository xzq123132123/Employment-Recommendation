"""技能需求分析页面"""

import streamlit as st
import pandas as pd
import plotly.express as px
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.sidebar import load_data, render_sidebar
from utils.skill_dictionary import get_categories

st.set_page_config(page_title="技能需求分析 - Career Radar", page_icon="🛠️", layout="wide")

css_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "style.css")
if os.path.exists(css_path):
    with open(css_path, encoding="utf-8") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

CHART_HEIGHT = 380
CHART_MARGIN = dict(l=0, r=0, t=30, b=0)


def extract_all_skills(df):
    """从数据中提取所有技能"""
    all_skills = []
    for tags in df["skill_tags"]:
        if isinstance(tags, list):
            all_skills.extend(tags)
        elif isinstance(tags, str):
            all_skills.extend([s.strip() for s in tags.strip("[]").split(",") if s.strip()])
    return all_skills


def extract_all_categories(df):
    """从数据中提取所有技能类别，若 skill_categories 列缺失则从 skill_tags 推导"""
    if "skill_categories" in df.columns:
        all_cats = []
        for cats in df["skill_categories"]:
            if isinstance(cats, list):
                all_cats.extend(cats)
            elif isinstance(cats, str):
                all_cats.extend([s.strip() for s in cats.strip("[]").split(",") if s.strip()])
        return all_cats
    # fallback: 从 skill_tags 推导类别
    from utils.skill_dictionary import get_skill_category
    all_cats = []
    for tags in df.get("skill_tags", []):
        if isinstance(tags, list):
            for t in tags:
                all_cats.append(get_skill_category(t))
        elif isinstance(tags, str):
            for t in [s.strip() for s in tags.strip("[]").split(",") if s.strip()]:
                all_cats.append(get_skill_category(t))
    return all_cats


def main():
    st.markdown("# 🛠️ 技能需求分析")
    st.markdown(
        '<div class="page-desc">洞察市场最热门的技术栈：技能类别分布、高频技能、技能与薪资关系、方向技能热力图。</div>',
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

    if "skill_tags" not in filtered.columns:
        st.info("📊 暂无技能数据")
        st.stop()

    all_skills = extract_all_skills(filtered)
    if not all_skills:
        st.info("📊 当前数据中未提取到技能标签")
        st.stop()

    skill_series = pd.Series(all_skills)
    skill_counts = skill_series.value_counts()

    # ── KPI ──
    st.markdown("### 技能概览")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("涉及技能数", f"{skill_counts.shape[0]} 种")
    with col2:
        st.metric("最高频技能", f"{skill_counts.index[0]}")
    with col3:
        if "skill_count" in filtered.columns and filtered["skill_count"].notna().any():
            st.metric("平均技能要求", f"{filtered['skill_count'].mean():.1f} 个")
        else:
            st.metric("技能总出现次数", f"{len(all_skills)} 次")
    with col4:
        all_cats = extract_all_categories(filtered)
        st.metric("涉及类别", f"{len(set(all_cats))} 类")

    st.markdown("---")

    # ── 技能类别分布 ──
    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("#### 技能类别分布")
        all_cats = extract_all_categories(filtered)
        if all_cats:
            cat_counts = pd.Series(all_cats).value_counts()
            fig = px.pie(
                values=cat_counts.values, names=cat_counts.index,
                hole=0.45, color_discrete_sequence=px.colors.qualitative.Set2,
            )
            fig.update_traces(textposition="inside", textinfo="percent+label")
            fig.update_layout(height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无类别数据")

    with col_right:
        st.markdown("#### 各类别技能数量")
        all_cats = extract_all_skills_with_cat(filtered)
        if all_cats:
            cat_skill_counts = pd.Series(all_cats).value_counts().sort_values(ascending=True)
            fig = px.bar(
                x=cat_skill_counts.values, y=cat_skill_counts.index, orientation="h",
                labels={"x": "技能出现次数", "y": "类别"},
                color=cat_skill_counts.values, color_continuous_scale="Tealgrn",
            )
            fig.update_layout(showlegend=False, yaxis=dict(autorange="reversed"), height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("暂无数据")

    st.markdown("---")

    # ── 高频技能 Top30 ──
    col_left2, col_right2 = st.columns(2)

    with col_left2:
        st.markdown("#### 高频技能 Top30")
        top30 = skill_counts.head(30)
        fig = px.bar(
            x=top30.index, y=top30.values,
            labels={"x": "技能", "y": "出现次数"},
            color=top30.values, color_continuous_scale="Blues",
        )
        fig.update_layout(xaxis_tickangle=-45, showlegend=False, height=CHART_HEIGHT, margin=CHART_MARGIN)
        st.plotly_chart(fig, use_container_width=True)

    # ── 技能词云 ──
    with col_right2:
        st.markdown("#### 技能词云")
        try:
            from wordcloud import WordCloud
            import matplotlib.pyplot as plt

            skill_freq = dict(zip(skill_counts.index[:50], skill_counts.values[:50]))
            import platform
            font_path = None
            if platform.system() == "Windows":
                candidates = [
                    "C:/Windows/Fonts/simhei.ttf",
                    "C:/Windows/Fonts/msyh.ttc",
                    "C:/Windows/Fonts/simsun.ttc",
                ]
            elif platform.system() == "Darwin":
                candidates = [
                    "/System/Library/Fonts/PingFang.ttc",
                    "/System/Library/Fonts/STHeiti Medium.ttc",
                    "/Library/Fonts/Arial Unicode.ttf",
                ]
            else:
                candidates = [
                    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
                    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
                    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
                    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                ]
            for fp in candidates:
                if os.path.exists(fp):
                    font_path = fp
                    break

            wc = WordCloud(
                width=800, height=400, background_color="white",
                font_path=font_path, max_words=50, colormap="viridis",
            )
            wc.generate_from_frequencies(skill_freq)
            fig_wc, ax = plt.subplots(figsize=(10, 5))
            ax.imshow(wc, interpolation="bilinear")
            ax.axis("off")
            st.pyplot(fig_wc)
            plt.close(fig_wc)
        except Exception:
            top20 = skill_counts.head(20)
            fig = px.bar(
                x=top20.values, y=top20.index, orientation="h",
                labels={"x": "出现次数", "y": "技能"},
                color=top20.values, color_continuous_scale="Viridis",
            )
            fig.update_layout(showlegend=False, yaxis=dict(autorange="reversed"), height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
            st.caption("（词云生成失败，已降级为柱状图展示）")

    st.markdown("---")

    # ── 技能与平均薪资关系 ──
    salary_col = "salary_avg"
    if salary_col in filtered.columns and filtered[salary_col].notna().any():
        st.markdown("#### 技能与平均薪资关系（Top20）")
        skill_salary = {}
        for _, row in filtered.iterrows():
            if pd.isna(row[salary_col]):
                continue
            tags = row["skill_tags"]
            if isinstance(tags, list):
                for t in tags:
                    skill_salary.setdefault(t, []).append(row[salary_col])
            elif isinstance(tags, str):
                for t in [s.strip() for s in tags.strip("[]").split(",") if s.strip()]:
                    skill_salary.setdefault(t, []).append(row[salary_col])

        if skill_salary:
            avg_salary = {k: sum(v)/len(v) for k, v in skill_salary.items() if len(v) >= 2}
            if avg_salary:
                avg_df = pd.DataFrame({"skill": list(avg_salary.keys()), "avg_salary": list(avg_salary.values())})
                avg_df = avg_df.sort_values("avg_salary", ascending=True).tail(20)
                fig = px.bar(
                    avg_df, x="avg_salary", y="skill", orientation="h",
                    labels={"avg_salary": "平均月薪（元）", "skill": "技能"},
                    color="avg_salary", color_continuous_scale="Oranges",
                )
                fig.update_layout(showlegend=False, yaxis=dict(autorange="reversed"), height=CHART_HEIGHT, margin=CHART_MARGIN)
                st.plotly_chart(fig, use_container_width=True)

    st.markdown("---")

    # ── 技能-方向热力图 ──
    st.markdown("#### 技能与岗位方向热力图")
    all_directions = filtered["job_direction"].value_counts().head(12).index.tolist()
    direction_options = sorted(all_directions)
    if direction_options and not skill_counts.empty:
        top_skills = skill_counts.head(15).index.tolist()
        heatmap_data = []
        for direction in direction_options:
            dir_df = filtered[filtered["job_direction"] == direction]
            dir_skills = extract_all_skills(dir_df)
            dir_skill_counts = pd.Series(dir_skills).value_counts() if dir_skills else pd.Series(dtype=int)
            row_data = {"方向": direction}
            for skill in top_skills:
                row_data[skill] = int(dir_skill_counts.get(skill, 0))
            heatmap_data.append(row_data)

        if heatmap_data:
            heat_df = pd.DataFrame(heatmap_data).set_index("方向")
            fig = px.imshow(
                heat_df.values,
                x=heat_df.columns.tolist(),
                y=heat_df.index.tolist(),
                labels={"x": "技能", "y": "岗位方向", "color": "出现次数"},
                color_continuous_scale="YlOrRd",
                aspect="auto",
            )
            fig.update_layout(height=CHART_HEIGHT + 80, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("暂无足够数据生成热力图")

    st.markdown("---")

    # ── 不同岗位方向的高频技能 ──
    st.markdown("#### 各岗位方向高频技能")
    if direction_options:
        direction = st.selectbox("选择岗位方向", direction_options)
        dir_df = filtered[filtered["job_direction"] == direction]
        dir_skills = extract_all_skills(dir_df)
        if dir_skills:
            dir_skill_counts = pd.Series(dir_skills).value_counts().head(15)
            fig = px.bar(
                x=dir_skill_counts.index, y=dir_skill_counts.values,
                labels={"x": "技能", "y": "出现次数"},
                color=dir_skill_counts.values, color_continuous_scale="Blues",
            )
            fig.update_layout(xaxis_tickangle=-45, showlegend=False, height=CHART_HEIGHT, margin=CHART_MARGIN)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info(f"该方向下暂无技能数据")

    # ── 技能统计表 ──
    st.markdown("#### 技能出现次数统计表")
    skill_table = pd.DataFrame({"技能": skill_counts.index, "出现次数": skill_counts.values})
    skill_table["占比"] = (skill_table["出现次数"] / len(filtered) * 100).round(1).astype(str) + "%"
    # 添加类别列
    from utils.skill_dictionary import get_skill_category
    skill_table["类别"] = skill_table["技能"].apply(get_skill_category)
    st.dataframe(skill_table, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.caption("Career Radar v1.0 | 数据仅供学习参考")


def extract_all_skills_with_cat(df):
    """提取所有技能的类别（一个技能对应一个类别，用于类别-次数统计）"""
    all_cats = []
    for _, row in df.iterrows():
        tags = row.get("skill_tags", [])
        if isinstance(tags, list):
            for t in tags:
                from utils.skill_dictionary import get_skill_category
                all_cats.append(get_skill_category(t))
        elif isinstance(tags, str):
            for t in [s.strip() for s in tags.strip("[]").split(",") if s.strip()]:
                from utils.skill_dictionary import get_skill_category
                all_cats.append(get_skill_category(t))
    return all_cats


if __name__ == "__main__":
    main()
