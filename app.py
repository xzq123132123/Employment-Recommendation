# -*- coding: utf-8 -*-
"""Career Compass 2.0 — 首页（专业就业与学习路线 AI）"""
from __future__ import annotations

import hmac
import html
import os

import streamlit as st

from compass.data import (
    all_skill_names,
    direction_by_id,
    load_courses,
    load_directions,
    load_graduate_catalog,
    load_major_catalog,
    load_majors,
    load_occupation_catalog,
    major_by_id,
)
from compass.auth import admin_login_configured, authenticate_admin, authenticate_detail, register_user, set_guest, set_login
from compass.database import is_database_configured
from compass.account import create_password_reset_request
from compass.legal import PRIVACY_NOTICE, USER_AGREEMENT
from compass.state import DEFAULT_PROFILE, get_profile
from compass.ui import flow_guide_html, flow_guide_next_step, hero, inject_css, sidebar_profile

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
        if hmac.compare_digest((entered or "").encode("utf-8"), str(expected).encode("utf-8")):
            st.session_state["cc_access_ok"] = True
            st.rerun()
        else:
            st.error("访问口令不正确")
    return False


if not _require_access():
    st.stop()


def _auth_gate():
    """未登录也未选游客时，显示登录/注册界面 + 下方游客模式入口。返回是否已进入应用。"""
    if st.session_state.pop("account_deleted_success", False):
        st.success("账号及其全部数据已永久删除。")
    if st.session_state.get("cc_user_id") or st.session_state.get("cc_guest_mode"):
        return True

    compass_svg = (
        '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">'
        '<circle cx="12" cy="12" r="9.5" stroke="currentColor" stroke-width="1.8" opacity="0.85"/>'
        '<polygon points="15.8,8.2 13.4,13.4 8.2,15.8 10.6,10.6" fill="currentColor"/>'
        '<circle cx="12" cy="12" r="1.4" fill="#1e1b4b"/>'
        '</svg>'
    )

    with st.container(key="cc-auth-shell"):
        brand, form = st.columns([1.08, 1], gap="small")
        with brand:
            st.markdown(
                '<div class="cc-auth-hero">'
                '<div class="cc-auth-grid"></div>'
                '<div class="cc-auth-brandline">'
                f'<span class="cc-auth-brand-mark">{compass_svg}</span>'
                '<span><div class="cc-auth-brand-name">Career Compass</div>'
                '<div class="cc-auth-brand-sub">专业就业与学习路线 AI · 2.0</div></span>'
                '</div>'
                '<div class="cc-auth-hero-body">'
                '<div class="cc-auth-eyebrow"><span class="cc-auth-dot"></span>从你的专业出发，到可执行行动</div>'
                '<div class="cc-auth-hero-title">看清就业方向，<br>走好下一步。</div>'
                '<p class="cc-auth-hero-sub">输入学历、专业和已学课程，用透明可解释的匹配模型，'
                '生成专属就业方向排行、四阶段学习路线与周计划。</p>'
                '<div class="cc-auth-stats">'
                '<div class="cc-auth-stat"><b>1026</b><span>专业目录（本+硕）</span></div>'
                '<div class="cc-auth-stat"><b>300</b><span>精选就业方向</span></div>'
                '<div class="cc-auth-stat"><b>1600</b><span>分阶段课程目录</span></div>'
                '</div>'
                '<div class="cc-auth-highlights">'
                '<div><span>✦</span> 透明四维打分与技能缺口拆解</div>'
                '<div><span>✦</span> AI 学习问答对话更新画像与排期</div>'
                '<div><span>✦</span> 一键导出排版精美的 Word / PDF 规划报告</div>'
                '</div>'
                '</div>'
                '<div class="cc-auth-hero-foot">Career Compass 2.0 · 每一步都有依据</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        with form:
            st.markdown(
                '<div class="cc-auth-panel-head">'
                '<div class="cc-auth-eyebrow-small">WELCOME</div>'
                '<div class="cc-auth-welcome">欢迎使用 Career Compass</div>'
                '<div class="cc-auth-desc">登录账号以云端同步个人画像与学习打卡，或直接游客体验。</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if not is_database_configured():
                st.markdown(
                    '<div class="cc-auth-dbnote">'
                    '<strong>本地演示模式</strong> · 未配置 <code>DATABASE_URL</code>，账号登录暂不可用，可直接点击下方游客模式体验。'
                    '</div>',
                    unsafe_allow_html=True,
                )

            tab_login, tab_register, tab_admin = st.tabs(["账号登录", "注册新账号", "管理员登录"])
            with tab_login:
                with st.form("cc_login_form", border=False):
                    login_user = st.text_input("账号", placeholder="请输入你的账号", key="cc_login_user")
                    login_pwd = st.text_input("密码", type="password", placeholder="请输入密码", key="cc_login_pwd")
                    do_login = st.form_submit_button("立即登录", type="primary", width="stretch")
                if do_login:
                    user, login_error = authenticate_detail(login_user, login_pwd)
                    if user:
                        set_login(user)
                        st.rerun()
                    else:
                        st.error(login_error or "账号或密码不正确，请再试一次")
                with st.expander("🔑 忘记密码？提交找回申请", expanded=False):
                    forgot_user = st.text_input("注册账号", placeholder="请输入你的账号", key="cc_forgot_user")
                    forgot_note = st.text_input("备注（可选）", placeholder="例如：原注册手机号后四位", key="cc_forgot_note")
                    if st.button("提交找回申请", key="cc_forgot_submit"):
                        ok, msg = create_password_reset_request(forgot_user, forgot_note)
                        (st.success if ok else st.error)(msg)

            with tab_register:
                with st.form("cc_register_form", border=False):
                    reg_user = st.text_input("新账号", placeholder="10–15 个字符，不含空格", key="cc_reg_user")
                    reg_pwd = st.text_input("设置密码", type="password", placeholder="10–15 位字符", key="cc_reg_pwd")
                    reg_pwd2 = st.text_input("确认密码", type="password", placeholder="再次输入密码", key="cc_reg_pwd2")
                    do_register = st.form_submit_button("创建账号", type="primary", width="stretch")
                if do_register:
                    if reg_pwd != reg_pwd2:
                        st.error("两次输入的密码不一致")
                    else:
                        ok, msg = register_user(reg_user, reg_pwd)
                        (st.success if ok else st.error)(msg)

            with tab_admin:
                if not admin_login_configured():
                    st.caption("管理员登录需在 Streamlit Secrets 配置 ADMIN_USERNAME（默认 admin）和 ADMIN_PASSWORD。")
                with st.form("cc_admin_login_form", border=False):
                    admin_user = st.text_input("管理员账号", placeholder="默认 admin", key="cc_admin_user")
                    admin_pwd = st.text_input("管理员密码", type="password", placeholder="请输入管理员密码", key="cc_admin_pwd")
                    do_admin_login = st.form_submit_button("进入管理员后台", type="primary", width="stretch")
                if do_admin_login:
                    admin = authenticate_admin(admin_user, admin_pwd)
                    if admin:
                        set_login(admin)
                        st.rerun()
                    else:
                        st.error("管理员账号或密码不正确")

            st.markdown('<div class="cc-auth-or"><span>或者</span></div>', unsafe_allow_html=True)
            if st.button("✨ 游客模式 · 免登录直接体验", key="cc_guest_btn", width="stretch"):
                set_guest()
                st.rerun()
            st.markdown(
                '<div class="cc-auth-guest-note">游客数据仅保存在当前浏览器会话，刷新或关闭后清空；随时可导出 Word / PDF 报告留存。</div>',
                unsafe_allow_html=True,
            )
            st.caption("注册、登录或继续使用即表示同意《用户协议》与《隐私说明》；登录后可在「账号设置」查看全文。")
            if st.button("📜 查看《用户协议》与《隐私说明》", key="cc_login_legal_btn", width="stretch"):
                _show_legal_dialog()
    return False


@st.dialog("📜 用户协议与隐私说明", width="large")
def _show_legal_dialog() -> None:
    """登录页用弹窗看全文：不要在窄表单栏里展开长文，否则左右两栏高度会失衡。"""
    st.markdown(USER_AGREEMENT)
    st.markdown("---")
    st.markdown(PRIVACY_NOTICE)


if not _auth_gate():
    st.stop()


def main():
    if st.session_state.get("cc_guest_mode"):
        st.markdown(
            '<div class="cc-guest-banner">'
            '<span class="cc-banner-badge">游客模式</span>'
            '<span>当前数据仅保存在浏览器会话，刷新或关闭页面后清空；需要长期留存可随时导出 Word / PDF 报告。</span>'
            '</div>',
            unsafe_allow_html=True,
        )
    else:
        uname = html.escape(str(st.session_state.get("cc_username", "")))
        st.markdown(
            '<div class="cc-guest-banner cc-user-banner">'
            f'<span class="cc-banner-badge cc-banner-badge--user">已登录 · {uname}</span>'
            '<span>你的个人画像、学习打卡和已完成课程会自动同步到账号。</span>'
            '</div>',
            unsafe_allow_html=True,
        )
    profile = get_profile()
    direction_count = len(load_directions())
    bachelor_count = len(load_major_catalog())
    graduate_count = len(load_graduate_catalog())
    major_count = bachelor_count + graduate_count
    occupation_count = len(load_occupation_catalog())
    course_count = len(load_courses())
    skill_count = len(all_skill_names())
    full_course_count = sum(1 for c in load_courses() if c.get("content_status") == "full")

    hero(
        "CAREER COMPASS · 2.0",
        "从你的专业出发，找到下一站",
        "输入学历、专业和已学课程，Career Compass 用透明可解释的匹配模型，为你推荐就业方向，并生成可执行的学习路线与周计划。",
        ["🎓 学历 × 专业 × 已学课程", "🎯 透明四维打分", "🗺️ 四阶段学习路线", "📄 一键导出 Word / PDF"],
        extra_html=flow_guide_html(),
    )
    _next_step = flow_guide_next_step()
    if _next_step:
        _next_label, _next_path = _next_step
        st.page_link(_next_path, label=f"👉 继续规划 · 下一步：{_next_label} →", width="stretch")

    sidebar_profile()

    # 统一 5 列核心数据看板（替代原先不对称的 3+2 网格）
    kpi_items = [
        ("🎯", f"{direction_count}", "个", "精选就业方向", "内置四维匹配模型"),
        ("🎓", f"{major_count}", "个", "专业目录（本+硕）", f"本科 {bachelor_count} + 硕士 {graduate_count}"),
        ("🧭", f"{occupation_count:,}", "个", "国家职业分类", "2022 职业大典"),
        ("📚", f"{course_count}", "条", "分阶段课程目录", f"{full_course_count} 门有完整学习包"),
        ("⚡", f"{skill_count}", "项", "核心技能标签", "自动识别技能缺口"),
    ]
    kpi_html = "".join(
        f'<div class="cc-kpi">'
        f'<div class="cc-kpi-top"><span class="cc-kpi-icon">{icon}</span><span class="cc-kpi-label">{label}</span></div>'
        f'<div class="cc-kpi-val">{val}<span>{unit}</span></div>'
        f'<div class="cc-kpi-sub">{sub}</div>'
        f'</div>'
        for icon, val, unit, label, sub in kpi_items
    )
    st.markdown(f'<div class="cc-kpi-grid">{kpi_html}</div>', unsafe_allow_html=True)

    st.markdown(
        '<div class="cc-sec-head">'
        '<div class="cc-sec-eyebrow">WORKFLOW</div>'
        '<h2>🧭 四步，得到你的专属路线</h2>'
        '<p>从填完画像到每日打卡，整个规划闭环透明可追溯。</p>'
        '</div>',
        unsafe_allow_html=True,
    )
    steps = [
        ("01", "🧑‍🎓", "补全个人画像", "选学历、选专业、勾选已学课程与技能，30 秒完成初始化。"),
        ("02", "🧭", "方向探索", "按专业适配、已有基础、学历门槛和兴趣，算出 300 个方向排行。"),
        ("03", "🗺️", "跟着路线学 + 打卡", "分阶段课程 + 周学习计划 + 每日打卡，学完一门分数即时更新。"),
        ("04", "🤖", "AI 智能体工作台", "一句话调全套工具：改画像、定计划、记打卡、复盘重排与导报告。"),
    ]
    steps_html = "".join(
        f'<div class="cc-step-card">'
        f'<div class="cc-step-top"><span class="cc-step-badge">STEP {num}</span><span class="cc-step-ico">{icon}</span></div>'
        f'<div class="cc-step-title">{title}</div>'
        f'<div class="cc-step-desc">{desc}</div>'
        f'</div>'
        for num, icon, title, desc in steps
    )
    st.markdown(f'<div class="cc-steps-grid">{steps_html}</div>', unsafe_allow_html=True)

    nav1, nav2, nav3, nav4 = st.columns(4)
    with nav1:
        st.page_link("pages/1_个人画像.py", label="🧑‍🎓 去补全个人画像 →", width="stretch")
    with nav2:
        st.page_link("pages/2_就业方向推荐.py", label="🧭 进入方向探索 →", width="stretch")
    with nav3:
        st.page_link("pages/3_学习路线.py", label="🗺️ 看我的学习路线 →", width="stretch")
    with nav4:
        st.page_link("pages/10_AI学习顾问.py", label="🤖 进入 AI 智能体工作台 →", width="stretch")

    st.markdown(
        '<div class="cc-sec-head cc-sec-head--spaced">'
        '<div class="cc-sec-eyebrow">MAJOR PREVIEW</div>'
        '<h2>🔥 热门专业速览</h2>'
        '<p>切换不同专业，快速预览专业—方向适配矩阵里的 Top 3 方向。</p>'
        '</div>',
        unsafe_allow_html=True,
    )
    major_options = load_majors()
    major_names = {m["id"]: m["name"] for m in major_options}
    with st.container(border=True):
        sel_col, info_col = st.columns([1.2, 2.2], gap="large")
        with sel_col:
            selected_major_id = st.selectbox(
                "选择一个专业查看适配方向",
                options=[m["id"] for m in major_options],
                format_func=lambda x: major_names[x],
                index=next((i for i, m in enumerate(major_options) if m["id"] == "cs"), 0),
            )
        major = major_by_id(selected_major_id)
        with info_col:
            st.markdown(
                f'<div class="cc-major-head">'
                f'<div class="cc-major-title">{html.escape(major["name"])}'
                f'<span class="cc-pill">{html.escape(major["category"])}</span>'
                f'<span class="cc-pill cc-pill--slate">{html.escape(major["degree"])}</span></div>'
                f'<div class="cc-major-summary">{html.escape(major["summary"])}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        top = sorted(major.get("direction_fit", {}).items(), key=lambda kv: -kv[1])[:3]
        dir_cards = []
        for i, (did, fit) in enumerate(top, 1):
            d = direction_by_id(did)
            dir_cards.append(
                f'<div class="cc-dir-card">'
                f'<div class="cc-dir-top">'
                f'<span class="cc-dir-rank">TOP {i}</span>'
                f'<span class="cc-dir-fit">{fit}% 适配</span>'
                f'</div>'
                f'<div class="cc-dir-name">{d["icon"]} {html.escape(d["name"])}</div>'
                f'<div class="cc-dir-bar"><div style="width:{min(100, max(0, int(fit)))}%"></div></div>'
                f'<div class="cc-dir-tag">{html.escape(d["tagline"])}</div>'
                f'<div class="cc-dir-meta">'
                f'<span>🎓 {html.escape(d["min_education"])}</span>'
                f'</div>'
                f'</div>'
            )
        st.markdown(f'<div class="cc-dir-grid">{"".join(dir_cards)}</div>', unsafe_allow_html=True)
        st.caption("注：此处展示专业—方向适配度；进入「方向探索 → 为我推荐」后会进一步叠加你的已学课程、自评技能、学历与兴趣。")

    st.markdown(
        '<div class="cc-sec-head cc-sec-head--spaced">'
        '<div class="cc-sec-eyebrow">CAPABILITIES</div>'
        '<h2>✨ Career Compass 能做什么</h2>'
        '<p>覆盖画像诊断、方向决策、路线规划、AI 伴学、打卡追踪与报告导出全流程。</p>'
        '</div>',
        unsafe_allow_html=True,
    )
    card_data = [
        ("🧑‍🎓", "个人画像", "录入学历、专业（1026 个全量可选，含本科 845 + 硕士 181）、已学课程、自评技能、兴趣与每周可投入时间。"),
        ("🧭", "方向探索", f"{direction_count} 个就业方向按四维透明打分排行，附推荐理由与核心技能缺口；也看专业方向适配图谱。"),
        ("🗺️", "学习路线", "按「基础奠基 → 核心进阶 → 项目实战 → 求职冲刺」四阶段系统组织课程。"),
        ("💬", "AI 学习问答", "基于当前画像的对话式问答：先学什么、这周怎么排、说一句即可同步更新画像。"),
        ("✅", "学习打卡", "记录每日学习时长、连续打卡天数与阶段里程碑，学完课程推荐分即时更新。"),
        ("📄", "报告导出", "一键生成并下载排版完整的个人职业与学习规划 Word（.docx）与 PDF 报告。"),
    ]
    features_html = "".join(
        f'<div class="cc-feature-card">'
        f'<div class="cc-feature-icon">{icon}</div>'
        f'<div class="cc-feature-title">{title}</div>'
        f'<div class="cc-feature-body">{body}</div>'
        f'</div>'
        for icon, title, body in card_data
    )
    st.markdown(f'<div class="cc-feature-grid">{features_html}</div>', unsafe_allow_html=True)

    m = major_by_id(profile.get("major_id", ""))
    sample_tag = "（示例画像，可去「个人画像」修改为你的信息）" if profile == DEFAULT_PROFILE else ""
    st.markdown(
        '<div class="cc-note">'
        f'<b>📌 当前画像</b>：{html.escape(profile.get("education", "本科"))} · {html.escape(m["name"] if m else "未选专业")}{sample_tag}。'
        '推荐分数基于内置知识库的启发式模型计算，仅作学习与求职规划参考；课程信息为整理示例，请结合目标岗位真实 JD 判断。'
        '</div>',
        unsafe_allow_html=True,
    )


# Streamlit 入口：不要依赖 __name__ == "__main__"（Cloud 上偶发不是这个值，
# 会导致 st.navigation 不执行、侧栏退回 Streamlit 默认的“全部 pages 文件”列表）。
if True:
    nav_sections = {
        "开始": [
            st.Page(main, title="首页", icon="🏠", default=True),
            st.Page("pages/10_AI学习顾问.py", title="AI 智能体工作台", icon="✨"),
            st.Page("pages/1_个人画像.py", title="个人画像", icon="🧑‍🎓"),
        ],
        "规划与执行": [
            st.Page("pages/2_就业方向推荐.py", title="方向探索", icon="🧭"),
            st.Page("pages/3_学习路线.py", title="学习路线", icon="🗺️"),
            st.Page("pages/6_学习计划.py", title="学习规划", icon="🗓️"),
            st.Page("pages/11_学习打卡.py", title="学习打卡", icon="✅"),
            st.Page("pages/7_报告导出.py", title="报告导出", icon="📄"),
        ],
        "资源与设置": [
            st.Page("pages/4_课程库.py", title="课程库", icon="📚"),
            st.Page("pages/8_专业大全.py", title="专业大全", icon="🎓"),
            st.Page("pages/9_职业大全.py", title="职业大全", icon="📖"),
            st.Page("pages/14_账号设置.py", title="账号设置", icon="⚙️"),
        ],
    }
    if st.session_state.get("cc_is_admin") and st.session_state.get("cc_user_id"):
        nav_sections["管理"] = [st.Page("admin/12_管理员后台.py", title="管理员后台", icon="🛡️")]
    nav = st.navigation(nav_sections, expanded=9)
    nav.run()
