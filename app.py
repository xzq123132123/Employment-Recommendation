# -*- coding: utf-8 -*-
"""Career Compass 2.0 — 首页（专业就业与学习路线 AI）"""
from __future__ import annotations

import os

import streamlit as st

from compass.data import (
    all_skill_names,
    direction_by_id,
    load_courses,
    load_directions,
    load_major_catalog,
    load_majors,
    load_occupation_catalog,
    major_by_id,
)
from compass.auth import authenticate, register_user, set_guest, set_login
from compass.database import is_database_configured
from compass.state import DEFAULT_PROFILE, get_profile
from compass.ui import hero, inject_css, sidebar_profile

st.set_page_config(page_title="Career Compass · 专业就业与学习路线 AI", page_icon="🧭", layout="wide", initial_sidebar_state="expanded")
inject_css()


def _require_access():
    """可选：在 Streamlit Secrets / 环境变量设置 APP_ACCESS_CODE 后，访问需先输入口令。"""
    try:
        expected = st.secrets.get("APP_ACCESS_CODE") or os.environ.get("APP_ACCESS_CODE")
    except Exception:
        expected = os.environ.get("APP_ACCESS_CODE")
    if not expected or st.session_state.get("cc_access_ok"):
        return True
    st.markdown("## 🔒 Career Compass · 私人入口")
    st.caption("请输入访问口令后进入。")
    entered = st.text_input("访问口令", type="password", key="cc_access_code_input")
    if st.button("进入"):
        if entered == str(expected):
            st.session_state["cc_access_ok"] = True
            st.rerun()
        else:
            st.error("访问口令不正确")
    return False


if not _require_access():
    st.stop()


def _auth_gate():
    """未登录也未选游客时，显示登录/注册界面 + 下方游客模式入口。返回是否已进入应用。"""
    if st.session_state.get("cc_user_id") or st.session_state.get("cc_guest_mode"):
        return True

    st.markdown(
        "<style>.stApp { background: radial-gradient(1200px 520px at 78% -10%, #dbeafe 0%, transparent 58%), "
        "radial-gradient(900px 460px at -10% 10%, #e0e7ff 0%, transparent 55%), #f8fafc; } "
        "header[data-testid='stHeader'] { background: transparent !important; }</style>",
        unsafe_allow_html=True,
    )
    with st.container(key="cc-auth-shell"):
        brand, form = st.columns([1.05, 1], gap="large")
        with brand:
            st.markdown(
                '<div class="cc-auth-hero">'
                '<div class="cc-auth-eyebrow">CAREER COMPASS · 2.0</div>'
                '<div class="cc-auth-hero-icon">🧭</div>'
                '<div class="cc-auth-hero-title">从你的专业出发，<br>找到下一站。</div>'
                '<p class="cc-auth-hero-sub">输入学历、专业和已学课程，得到可解释的就业方向推荐、'
                '四阶段学习路线和可执行周计划。</p>'
                '<div class="cc-auth-features">'
                '<div><b>845</b> 个本科专业</div><div><b>60</b> 个就业方向</div><div><b>400</b> 门精选课程</div>'
                '</div>'
                '<div class="cc-auth-hero-foot">🎯 方向推荐　·　🗺️ 学习路线　·　📄 Word / PDF 报告</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        with form:
            st.markdown(
                '<div class="cc-auth-welcome">欢迎回来 👋</div>'
                '<div class="cc-auth-desc">登录后，你的画像、学习打卡和学习计划会保存到账号。</div>',
                unsafe_allow_html=True,
            )
            if not is_database_configured():
                st.markdown(
                    '<div class="cc-auth-dbnote">⚙️ 本地演示：未配置 DATABASE_URL，登录暂不可用，请先用下方游客模式。</div>',
                    unsafe_allow_html=True,
                )

            tab_login, tab_register = st.tabs(["登录", "注册账号"])
            with tab_login:
                with st.form("cc_login_form"):
                    login_user = st.text_input("账号", placeholder="输入你的账号", key="cc_login_user")
                    login_pwd = st.text_input("密码", type="password", placeholder="输入密码", key="cc_login_pwd")
                    do_login = st.form_submit_button("登录", type="primary", width="stretch")
                if do_login:
                    user = authenticate(login_user, login_pwd)
                    if user:
                        set_login(user)
                        st.rerun()
                    else:
                        st.error("账号或密码不正确，请再试一次" if is_database_configured() else "未配置数据库，请使用游客模式")

            with tab_register:
                with st.form("cc_register_form"):
                    reg_user = st.text_input("新账号（2–24 个字符）", key="cc_reg_user")
                    reg_pwd = st.text_input("密码（至少 6 位）", type="password", key="cc_reg_pwd")
                    reg_pwd2 = st.text_input("确认密码", type="password", key="cc_reg_pwd2")
                    do_register = st.form_submit_button("注册账号", width="stretch")
                if do_register:
                    if reg_pwd != reg_pwd2:
                        st.error("两次输入的密码不一致")
                    else:
                        ok, msg = register_user(reg_user, reg_pwd)
                        (st.success if ok else st.error)(msg)

            st.markdown('<div class="cc-auth-or"><span>或</span></div>', unsafe_allow_html=True)
            if st.button("👤 游客模式 · 不登录直接使用（数据不保存）", key="cc_guest_btn", width="stretch"):
                set_guest()
                st.rerun()
            st.markdown('<div class="cc-auth-guest-note">游客模式：画像、打卡和已学课程只保存在当前浏览器会话，刷新或关闭页面后清空。</div>', unsafe_allow_html=True)
    return False


if not _auth_gate():
    st.stop()

if st.session_state.get("cc_guest_mode"):
    st.markdown(
        '<div class="cc-guest-banner">👤 游客模式：数据仅保存在当前浏览器会话，刷新或关闭页面后清空；需要留存请导出报告。</div>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        f'<div class="cc-guest-banner cc-user-banner">👤 已登录：{st.session_state.get("cc_username", "")} · 你的画像和打卡会保存到账号。</div>',
        unsafe_allow_html=True,
    )


def main():
    profile = get_profile()
    direction_count = len(load_directions())
    major_count = len(load_major_catalog())
    occupation_count = len(load_occupation_catalog())
    course_count = len(load_courses())
    skill_count = len(all_skill_names())

    hero(
        "CAREER COMPASS · 2.0",
        "从你的专业出发，找到下一站",
        "输入学历、专业和已学课程，Career Compass 用透明的匹配模型，为你推荐就业方向，并生成可执行的学习路线与课程清单。",
        ["🎓 学历 × 专业 × 已学课程", "🎯 可解释的匹配", "🗺️ 四阶段学习路线"],
    )

    sidebar_profile()

    top1, top2, top3 = st.columns(3)
    top1.metric("精选就业方向", f"{direction_count} 个")
    top2.metric("本科专业（2025）", f"{major_count} 个")
    top3.metric("国家职业分类", f"{occupation_count} 个")
    sub1, sub2 = st.columns(2)
    sub1.metric("精选课程", f"{course_count} 门")
    sub2.metric("技能标签", f"{skill_count} 项")
    st.caption("📚 专业大全 / 职业大全里可检索教育部《普通高等学校本科专业目录（2025年）》845 个本科专业、《中华人民共和国职业分类大典（2022年版）》1,639 个细类职业。")

    st.markdown("## 🧭 四步，得到你的专属路线")
    step_cols = st.columns(4)
    steps = [
        ("01 · 补全个人画像", "选学历、选专业、勾选学过的课程和技能，30 秒完成。", "🧑‍🎓"),
        ("02 · 查看方向推荐", "按专业适配、已有基础、学历门槛和兴趣，算出最适合你的就业方向。", "🎯"),
        ("03 · 跟着路线学 + 打卡", "分阶段课程 + 周计划 + 学习打卡，学完一门匹配分立即更新。", "🗺️"),
        ("04 · 问 AI 学习顾问", "不懂就问：先学什么、这周怎么排、两个方向怎么比。", "💬"),
    ]
    for col, (title, desc, icon) in zip(step_cols, steps):
        with col:
            st.markdown(
                f'<div class="cc-step"><div class="cc-step-num">{icon} {title}</div>'
                f'<div class="cc-step-desc">{desc}</div></div>',
                unsafe_allow_html=True,
            )

    st.markdown("")
    nav1, nav2, nav3, nav4 = st.columns(4)
    with nav1:
        st.page_link("pages/1_个人画像.py", label="🧑‍🎓 去补全个人画像", width="stretch")
    with nav2:
        st.page_link("pages/2_就业方向推荐.py", label="🎯 看我的方向推荐", width="stretch")
    with nav3:
        st.page_link("pages/3_学习路线.py", label="🗺️ 看我的学习路线", width="stretch")
    with nav4:
        st.page_link("pages/10_AI学习顾问.py", label="💬 问 AI 学习顾问", width="stretch")

    st.markdown("---")
    st.markdown("## 🔥 热门专业速览")
    major_options = load_majors()
    major_names = {m["id"]: m["name"] for m in major_options}
    selected_major_id = st.selectbox(
        "选一个专业，看看它的适配方向",
        options=[m["id"] for m in major_options],
        format_func=lambda x: major_names[x],
        index=next((i for i, m in enumerate(major_options) if m["id"] == "cs"), 0),
    )
    major = major_by_id(selected_major_id)
    st.markdown(f"**{major['name']}** · {major['category']} · {major['degree']}")
    st.caption(major["summary"])
    top = sorted(major.get("direction_fit", {}).items(), key=lambda kv: -kv[1])[:3]
    for i, (did, fit) in enumerate(top, 1):
        d = direction_by_id(did)
        st.markdown(
            f'<div class="cc-course"><b>{i}. {d["icon"]} {d["name"]}</b>　<span class="cc-pill">{fit}% 专业适配</span>'
            f'<div class="cc-course-meta">{d["tagline"]} · 最低学历 {d["min_education"]} · {d["salary_range"]}</div></div>',
            unsafe_allow_html=True,
        )
    st.caption("这里的专业适配分来自内置专业—方向适配矩阵；完整推荐还会叠加你的已学课程、技能、学历与兴趣。")

    st.markdown("---")
    st.markdown("## ✨ Career Compass 能做什么")
    cards = st.columns(3)
    card_data = [
        ("🧑‍🎓", "个人画像", "学历、专业、已学课程、技能、兴趣、每周学习时间。"),
        ("🎯", "方向推荐", f"{direction_count} 个就业方向的匹配度排行，附推荐理由与技能缺口。"),
        ("🗺️", "学习路线", "按「基础 → 核心 → 项目 → 求职」四阶段组织课程。"),
        ("💬", "AI 学习顾问", "基于画像的对话式问答：先学什么、这周怎么安排、还缺哪些技能。"),
        ("✅", "学习打卡", "记录学习进度和连续打卡，学完自动更新画像与推荐分数。"),
        ("📄", "报告导出", "一键导出个人职业与学习规划 Word / PDF 报告。"),
    ]
    for col, (icon, title, body) in zip(cards, card_data):
        with col:
            st.markdown(
                f'<div class="cc-card"><div class="cc-icon">{icon}</div>'
                f'<div class="cc-card-title">{title}</div><div class="cc-card-body">{body}</div></div>',
                unsafe_allow_html=True,
            )

    st.markdown("")
    m = major_by_id(profile.get("major_id", ""))
    sample_tag = " · 示例画像（去「个人画像」改成你的）" if profile == DEFAULT_PROFILE else ""
    st.markdown(
        '<div class="cc-note">📌 当前画像' + sample_tag + '：'
        f'{profile.get("education", "本科")} · {m["name"] if m else "未选专业"}'
        '。推荐分数是内置知识库的启发式结果，仅用于学习规划参考，不是官方测评；课程与薪资信息为整理示例，请以目标岗位 JD 为准。</div>',
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    nav = st.navigation(
        {
            "核心功能": [
                st.Page(main, title="首页", icon="🏠", default=True),
                st.Page("pages/1_个人画像.py", title="个人画像", icon="🧑‍🎓"),
                st.Page("pages/2_就业方向推荐.py", title="方向推荐", icon="🎯"),
                st.Page("pages/3_学习路线.py", title="学习路线", icon="🗺️"),
                st.Page("pages/4_课程库.py", title="课程库", icon="📚"),
                st.Page("pages/5_专业方向图谱.py", title="专业方向图谱", icon="🕸️"),
                st.Page("pages/6_学习计划.py", title="学习计划", icon="🗓️"),
                st.Page("pages/10_AI学习顾问.py", title="AI 学习顾问", icon="💬"),
                st.Page("pages/11_学习打卡.py", title="学习打卡", icon="✅"),
                st.Page("pages/7_报告导出.py", title="报告导出", icon="📄"),
            ],
            "数据目录": [
                st.Page("pages/8_专业大全.py", title="专业大全", icon="🎓"),
                st.Page("pages/9_职业大全.py", title="职业大全", icon="🧭"),
            ],
        },
        expanded=True,
    )
    nav.run()
