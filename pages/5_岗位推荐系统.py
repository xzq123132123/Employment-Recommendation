"""岗位推荐系统页面"""

import streamlit as st
import pandas as pd
import plotly.express as px
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.sidebar import load_data
from utils.recommender import recommend_jobs, get_direction_skill_suggestion
from utils.skill_dictionary import get_skill_names

st.set_page_config(page_title="岗位推荐 - Career Radar", page_icon="🎯", layout="wide")

css_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "style.css")
if os.path.exists(css_path):
    with open(css_path, encoding="utf-8") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


def render_score_bar(label: str, score: float, weight: str):
    """用进度条展示匹配分数"""
    pct = int(score * 100)
    color = "#38a169" if pct >= 80 else "#d69e2e" if pct >= 50 else "#e53e3e"
    st.markdown(
        f"""
        <div style="margin-bottom:6px;">
            <span style="font-size:0.85rem; color:#4a5568;">{label}（{weight}）</span>
            <div style="background:#edf2f7; border-radius:4px; height:8px; margin-top:2px;">
                <div style="background:{color}; width:{pct}%; height:100%; border-radius:4px;"></div>
            </div>
            <span style="font-size:0.75rem; color:#718096;">{pct}%</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def main():
    st.markdown("# 🎯 岗位推荐系统")
    st.markdown(
        '<div class="page-desc">根据您的技能和偏好，多维度智能匹配推荐最适合的岗位，并给出针对性技能提升建议。</div>',
        unsafe_allow_html=True,
    )

    df = load_data()
    if df.empty:
        st.warning("⚠️ 未找到数据文件")
        st.stop()

    # ── 用户输入 ──
    st.markdown("### 请输入您的信息")

    all_skills = get_skill_names()
    cities = sorted(df["city"].dropna().unique().tolist())
    directions = ["不限"] + sorted(df["job_direction"].dropna().unique().tolist())
    experiences = ["在校/应届", "1-3年", "3-5年", "5-10年", "10年以上"]
    educations = ["大专", "本科", "硕士", "博士"]

    col1, col2 = st.columns(2)

    with col1:
        user_skills = st.multiselect(
            "🛠️ 我的技能（可多选）",
            options=all_skills,
            default=["Python", "PyTorch"],
            help="选择您掌握的技能",
        )
        user_city = st.selectbox("🏙️ 期望工作城市", options=["不限"] + cities, index=0)
        min_salary = st.number_input(
            "💰 最低期望月薪（元，0表示不限）",
            min_value=0, max_value=200000, value=0, step=5000,
        )

    with col2:
        user_direction = st.selectbox("🎯 期望岗位方向", options=directions, index=0)
        col_exp, col_edu = st.columns(2)
        with col_exp:
            user_exp = st.selectbox("📅 我的经验", experiences, index=2)
        with col_edu:
            user_edu = st.selectbox("🎓 我的学历", educations, index=1)

    custom_skills = st.text_input(
        "💡 其他技能（逗号分隔，可选）",
        placeholder="例如：LangChain, RAG, Agent",
    )
    if custom_skills:
        extra = [s.strip() for s in custom_skills.split(",") if s.strip()]
        user_skills = list(set(user_skills + extra))

    st.markdown("---")

    # ── 推荐结果 ──
    if st.button("🔍 开始推荐", type="primary", use_container_width=True):
        if not user_skills:
            st.warning("⚠️ 请至少选择一项技能")
            st.stop()

        with st.spinner("正在匹配推荐岗位..."):
            results = recommend_jobs(
                df=df, user_skills=user_skills,
                user_city=user_city if user_city != "不限" else "",
                user_direction=user_direction,
                user_exp=user_exp, user_edu=user_edu,
                min_salary=min_salary, top_n=10,
            )

        if results.empty:
            st.info("🔍 未找到匹配的岗位，请尝试放宽筛选条件（如降低最低薪资、选择更多城市）")
            st.stop()

        st.markdown(f"### 推荐岗位 Top{len(results)}")

        # 匹配分数总览图
        fig = px.bar(
            results, x=results.index.astype(str), y="total_score",
            labels={"x": "推荐排名", "y": "匹配分数"},
            color="total_score", color_continuous_scale="RdYlGn", range_y=[0, 1],
        )
        fig.update_layout(showlegend=False, height=300, margin=dict(l=0, r=0, t=20, b=0))
        st.plotly_chart(fig, use_container_width=True)

        st.markdown("---")

        # 逐条展示推荐结果
        for idx, row in results.iterrows():
            # 卡片标题
            score_pct = int(row["total_score"] * 100)
            score_color = "#38a169" if score_pct >= 80 else "#d69e2e" if score_pct >= 50 else "#e53e3e"

            with st.expander(
                f"**第 {idx} 名：{row['job_title']}** — {row['company']} | "
                f"{row['city']} | {row['salary']} | "
                f"匹配度 {score_pct}%",
                expanded=(idx == 1),
            ):
                # 基本信息
                col_a, col_b, col_c = st.columns(3)
                with col_a:
                    st.markdown(f"**城市：** {row['city']}")
                    st.markdown(f"**薪资：** {row['salary']}")
                with col_b:
                    st.markdown(f"**经验：** {row['experience']}")
                    st.markdown(f"**学历：** {row['education']}")
                with col_c:
                    st.markdown(f"**方向：** {row['job_direction']}")
                    if row.get("job_url") and str(row["job_url"]).startswith("http"):
                        st.markdown(f"**链接：** [查看岗位]({row['job_url']})")

                st.markdown("")

                # 匹配分数进度条
                st.markdown("**匹配分数明细：**")
                col_s1, col_s2 = st.columns(2)
                with col_s1:
                    render_score_bar("技能匹配", row["skill_score"], "50%")
                    render_score_bar("城市匹配", row["city_score"], "15%")
                    render_score_bar("方向匹配", row["direction_score"], "20%")
                with col_s2:
                    render_score_bar("经验匹配", row["exp_score"], "10%")
                    render_score_bar("学历匹配", row["edu_score"], "5%")
                    # 总分
                    st.markdown(
                        f"""<div style="margin-top:12px; padding:8px 12px; background:#ebf8ff;
                        border-radius:6px; border-left:4px solid #3182ce;">
                        <strong>总匹配度：{score_pct}%</strong></div>""",
                        unsafe_allow_html=True,
                    )

                st.markdown("")

                # 技能匹配详情
                matched = row["matched_skills"]
                missing = row["missing_skills"]
                col_sk1, col_sk2 = st.columns(2)
                with col_sk1:
                    if matched:
                        st.markdown(f"**✅ 已匹配技能（{len(matched)}项）：** {', '.join(matched)}")
                    else:
                        st.markdown("**✅ 已匹配技能：** 无")
                with col_sk2:
                    if missing:
                        st.markdown(f"**❌ 缺失技能（{len(missing)}项）：** {', '.join(missing[:8])}")
                    else:
                        st.markdown("**❌ 缺失技能：** 无短板")

                # 推荐理由
                if row.get("reason"):
                    st.markdown(f"**📝 推荐理由：** {row['reason']}")

                # 补技能建议
                if row.get("skill_suggestion"):
                    st.markdown(f"**💡 补技能建议：** {row['skill_suggestion']}")

        st.markdown("---")
        st.caption("Career Radar v1.0 | 推荐结果仅供参考")
    else:
        st.info("👆 请填写您的技能和偏好，然后点击「开始推荐」按钮")


if __name__ == "__main__":
    main()
