"""报告导出页面"""

import streamlit as st
import pandas as pd
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.sidebar import load_data, render_sidebar
from utils.report_generator import generate_report

st.set_page_config(page_title="报告导出 - Career Radar", page_icon="📄", layout="wide")

css_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "style.css")
if os.path.exists(css_path):
    with open(css_path, encoding="utf-8") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


def main():
    st.markdown("# 📄 报告导出")
    st.markdown(
        '<div class="page-desc">一键生成岗位市场分析报告，支持下载 Markdown 报告和清洗后的 CSV 数据。报告内容基于当前筛选条件自动生成。</div>',
        unsafe_allow_html=True,
    )

    df = load_data()
    if df.empty:
        st.warning("⚠️ 未找到数据文件")
        st.stop()

    filtered = render_sidebar(df, show_salary=False)

    st.markdown("---")

    # ── 数据概况 ──
    st.markdown("### 当前数据概况")
    salary_col = "salary_avg"
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("岗位数", f"{len(filtered)} 个")
    with col2:
        st.metric("城市数", f"{filtered['city'].nunique()} 个")
    with col3:
        st.metric("方向数", f"{filtered['job_direction'].nunique()} 个")
    with col4:
        ind_count = filtered["industry_category"].nunique() if "industry_category" in filtered.columns else 0
        st.metric("行业数", f"{ind_count} 个")

    if not filtered.empty:
        col5, col6, col7, col8 = st.columns(4)
        with col5:
            st.metric("公司数", f"{filtered['company'].nunique()} 家")
        with col6:
            skill_count = 0
            if "skill_tags" in filtered.columns:
                all_s = []
                for t in filtered["skill_tags"]:
                    if isinstance(t, list):
                        all_s.extend(t)
                    elif isinstance(t, str):
                        all_s.extend([s.strip() for s in t.strip("[]").split(",") if s.strip()])
                skill_count = len(set(all_s))
            st.metric("涉及技能", f"{skill_count} 种")
        with col7:
            if salary_col in filtered.columns and filtered[salary_col].notna().any():
                st.metric("平均月薪", f"¥{int(filtered[salary_col].mean()):,}")
            else:
                st.metric("平均月薪", "暂无")
        with col8:
            if salary_col in filtered.columns and filtered[salary_col].notna().any():
                st.metric("薪资中位数", f"¥{int(filtered[salary_col].median()):,}")
            else:
                st.metric("薪资中位数", "暂无")

    st.markdown("---")

    # ── 生成报告 ──
    st.markdown("### 生成分析报告")

    col_btn1, col_btn2 = st.columns(2)

    with col_btn1:
        gen_report = st.button("📄 生成 Markdown 报告", type="primary", use_container_width=True)

    with col_btn2:
        st.markdown(
            '<div style="padding:8px 0; color:#718096; font-size:0.9rem;">'
            '报告包含：项目简介、数据概况、行业分布、城市分布、薪资分析、学历经验、方向分析、技能需求、高薪 Top10、求职建议、局限性、扩展方向'
            '</div>',
            unsafe_allow_html=True,
        )

    if gen_report:
        if filtered.empty:
            st.info("当前筛选条件下无数据，请调整筛选条件后重试。")
            st.stop()

        with st.spinner("正在生成报告..."):
            report_md = generate_report(filtered)

        st.markdown("#### 报告预览")
        st.markdown(report_md)

        now_str = datetime.now().strftime("%Y%m%d_%H%M")
        st.download_button(
            label="⬇️ 下载 Markdown 报告",
            data=report_md,
            file_name=f"career_radar_report_{now_str}.md",
            mime="text/markdown",
            use_container_width=True,
        )

    st.markdown("---")

    # ── 下载数据 ──
    st.markdown("### 下载数据")

    col_dl1, col_dl2 = st.columns(2)

    with col_dl1:
        csv_filtered = filtered.to_csv(index=False, encoding="utf-8-sig")
        st.download_button(
            label="⬇️ 下载筛选后的数据（CSV）",
            data=csv_filtered,
            file_name=f"jobs_filtered_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv", use_container_width=True,
        )
        st.caption(f"包含 {len(filtered)} 条记录，{len(filtered.columns)} 个字段")

    with col_dl2:
        csv_all = df.to_csv(index=False, encoding="utf-8-sig")
        st.download_button(
            label="⬇️ 下载全部清洗数据（CSV）",
            data=csv_all,
            file_name=f"jobs_clean_{datetime.now().strftime('%Y%m%d')}.csv",
            mime="text/csv", use_container_width=True,
        )
        st.caption(f"包含 {len(df)} 条记录，{len(df.columns)} 个字段")

    st.markdown("---")

    # ── 数据预览 ──
    st.markdown("### 数据预览")
    preview_cols = ["job_title", "company", "city", "salary", "experience", "education",
                    "industry_category", "job_direction"]
    available = [c for c in preview_cols if c in filtered.columns]
    if not filtered.empty:
        preview_df = filtered[available].head(20).copy()
        col_rename = {
            "job_title": "岗位名称", "company": "公司", "city": "城市",
            "salary": "薪资", "experience": "经验", "education": "学历",
            "industry_category": "行业", "job_direction": "方向",
        }
        preview_df = preview_df.rename(columns=col_rename)
        st.dataframe(preview_df, use_container_width=True, hide_index=True)
        st.caption(f"显示前 20 条，共 {len(filtered)} 条")
    else:
        st.info("当前筛选条件下无数据")

    st.markdown("---")
    st.caption("Career Radar v1.0 | 数据仅供学习参考")


if __name__ == "__main__":
    main()
