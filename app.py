# -*- coding: utf-8 -*-
"""Career Compass 2.0 — 首页（专业就业与学习路线 AI）"""
from __future__ import annotations

import hmac
import html
import os

import streamlit as st

from compass.data import (
    all_skill_names,
    load_courses,
    load_directions,
    load_graduate_catalog,
    load_major_catalog,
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
                f'<div class="cc-auth-stat"><b>{len(load_major_catalog()) + len(load_graduate_catalog())}</b><span>专业目录（本+硕）</span></div>'
                f'<div class="cc-auth-stat"><b>{len(load_directions())}</b><span>精选就业方向</span></div>'
                f'<div class="cc-auth-stat"><b>{len(load_courses())}</b><span>分阶段课程目录</span></div>'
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
                '<div class="cc-auth-guest-note">游客模式仅支持浏览界面与基础规划工具（不开放 AI 智能体对话与个人知识库）；登录账号即可解锁完整 AI 能力并云端同步。</div>',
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
            '<span class="cc-banner-badge">游客浏览模式</span>'
            '<span>当前可浏览方向探索、路线计划、课程库与百科；AI 智能体对话与个人知识库需登录后使用。</span>'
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
        '<div class="cc-sec-eyebrow">QUICK START</div>'
        '<h2>🚀 两种开始方式</h2>'
        '<p>想省心直接进智能体对话驱动全流程，或按左侧规划链路一步步精细微调。</p>'
        '</div>',
        unsafe_allow_html=True,
    )
    e1, e2 = st.columns(2, gap="medium")
    with e1:
        with st.container(border=True):
            st.markdown("#### ✨ 对话式规划 · AI 智能体工作台")
            st.caption("说一句话即可同步更新画像、测算 300 方向、生成周计划、记打卡、复盘重排并直接下载 Word/PDF 报告。")
            st.page_link("pages/10_AI学习顾问.py", label="✨ 进入 AI 智能体工作台 →", width="stretch")
    with e2:
        with st.container(border=True):
            st.markdown("#### 🧑‍🎓 表单式规划 · 手动完善画像")
            st.caption("在结构化表单里勾选学历、专业（1026 个本+硕全量可选）、已学课程、技能与每周时间，再看方向与路线。")
            st.page_link("pages/1_个人画像.py", label="🧑‍🎓 去完善个人画像 →", width="stretch")

    st.markdown(
        '<div class="cc-sec-head">'
        '<div class="cc-sec-eyebrow">SHORTCUTS</div>'
        '<h2>🧭 核心功能直达</h2>'
        '</div>',
        unsafe_allow_html=True,
    )
    nav1, nav2, nav3, nav4 = st.columns(4)
    with nav1:
        st.page_link("pages/2_就业方向推荐.py", label="🧭 方向探索与图谱 →", width="stretch")
    with nav2:
        st.page_link("pages/3_学习路线.py", label="🗺️ 路线与周计划 →", width="stretch")
    with nav3:
        st.page_link("pages/11_学习打卡.py", label="✅ 学习打卡复盘 →", width="stretch")
    with nav4:
        st.page_link("pages/7_报告导出.py", label="📄 导出规划报告 →", width="stretch")

    m = major_by_id(profile.get("major_id", ""))
    sample_tag = "（示例画像，可去「个人画像」或「AI 智能体工作台」修改为你的信息）" if profile == DEFAULT_PROFILE else ""
    st.markdown(
        '<div class="cc-note" style="margin-top:1.2rem">'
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
            st.Page("pages/3_学习路线.py", title="路线与计划", icon="🗺️"),
            st.Page("pages/11_学习打卡.py", title="学习打卡", icon="✅"),
            st.Page("pages/7_报告导出.py", title="报告导出", icon="📄"),
        ],
        "资源与账号": [
            st.Page("pages/15_个人知识库.py", title="个人知识库", icon="🗂️"),
            st.Page("pages/4_课程库.py", title="课程库", icon="📚"),
            st.Page("pages/8_专业大全.py", title="专业与职业百科", icon="📖"),
            st.Page("pages/14_账号设置.py", title="账号设置", icon="⚙️"),
        ],
    }
    if st.session_state.get("cc_is_admin") and st.session_state.get("cc_user_id"):
        nav_sections["管理"] = [st.Page("admin/12_管理员后台.py", title="管理员后台", icon="🛡️")]
    nav = st.navigation(nav_sections, expanded=True)
    nav.run()
