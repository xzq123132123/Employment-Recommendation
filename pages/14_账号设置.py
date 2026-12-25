# -*- coding: utf-8 -*-
"""账号设置：修改密码、数据导出、删除账号、用户协议与隐私说明。"""
from __future__ import annotations

import json

import streamlit as st

from compass.account import change_user_password, delete_user_account, export_user_data
from compass.auth import logout
from compass.legal import PRIVACY_NOTICE, USER_AGREEMENT
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("账号设置", "⚙️")
sidebar_profile()

st.markdown('<span id="cc-account-page-marker"></span>', unsafe_allow_html=True)
compact_header("CAREER COMPASS · 账号设置", "⚙️ 账号设置",
               "管理你的登录密码、个人数据与隐私设置。", ["🔐 修改密码", "📦 数据导出", "🗑️ 删除账号"])
uid = st.session_state.get("cc_user_id")
if not uid:
    st.info("当前是游客模式，没有需要管理的账号。请登录后使用修改密码、数据导出和删除账号；以下可查看用户协议与隐私说明。")
    with st.expander("📜 用户协议（摘要）", expanded=False):
        st.markdown(USER_AGREEMENT)
    with st.expander("🔐 隐私说明", expanded=False):
        st.markdown(PRIVACY_NOTICE)
    st.stop()

username = str(st.session_state.get("cc_username", ""))
st.caption(f"当前登录账号：**{username}**（ID {uid}）")
if st.session_state.pop("account_flash", None):
    st.success(st.session_state.pop("_account_flash_text", ""))

tab_pwd, tab_data, tab_delete, tab_legal = st.tabs(["🔐 修改密码", "📦 数据导出", "🗑️ 删除账号", "📜 用户协议与隐私"])

with tab_pwd:
    st.markdown("### 🔐 修改登录密码")
    st.caption("先输入当前密码验证身份，再设置 10–15 位新密码。管理员无法查看你的密码。")
    with st.form("change_password_form"):
        cur = st.text_input("当前密码", type="password", key="account_cur_pwd")
        new1 = st.text_input("新密码（10–15 位）", type="password", key="account_new_pwd")
        new2 = st.text_input("确认新密码", type="password", key="account_new_pwd2")
        submitted = st.form_submit_button("保存新密码", type="primary", width="stretch")
    if submitted:
        if new1 != new2:
            st.error("两次输入的新密码不一致")
        else:
            ok, msg = change_user_password(str(uid), cur, new1)
            if ok:
                st.session_state["account_flash"] = True
                st.session_state["_account_flash_text"] = msg
                st.rerun()
            else:
                st.error(msg)

with tab_data:
    st.markdown("### 📦 导出我的全部数据")
    st.caption("下载一个 JSON 文件：账号信息、画像、打卡、已完成课程、学习目标、Agent 运行记录、AI 对话。")
    data = export_user_data(str(uid))
    if data:
        st.json({
            "账号": data["account"]["username"],
            "已学课程": len(data.get("completed_courses", [])),
            "打卡": len(data.get("checkins", [])),
            "学习目标": 1 if data.get("learning_goal") else 0,
            "Agent 运行记录": len(data.get("agent_runs", [])),
            "AI 对话段数": len(data.get("advisor_conversations", [])),
        })
        st.download_button(
            "⬇️ 下载我的全部数据（JSON）",
            data=json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name=f"career_compass_data_{username}.json",
            mime="application/json",
            width="stretch",
            key="account_download_data",
        )
    else:
        st.info("暂无可导出的数据。")

with tab_delete:
    st.markdown("### 🗑️ 删除账号")
    st.warning("删除后，这个账号的画像、打卡、已完成课程、学习目标、Agent 运行记录和 AI 对话都会**永久清空，无法恢复**。")
    confirm = st.checkbox("我已了解并确认永久删除我的账号和全部数据", key="account_delete_confirm")
    if st.button("永久删除我的账号", type="primary", disabled=not confirm, width="stretch", key="account_delete_btn"):
        ok, msg = delete_user_account(str(uid))
        if ok:
            logout()
            st.session_state["account_deleted_success"] = True
            st.rerun()
        else:
            st.error(msg)

with tab_legal:
    with st.expander("📜 用户协议（摘要）", expanded=True):
        st.markdown(USER_AGREEMENT)
    with st.expander("🔐 隐私说明", expanded=True):
        st.markdown(PRIVACY_NOTICE)

st.markdown("---")
st.caption("修改密码后请用新密码重新登录；如忘记密码，可在登录页「忘记密码」提交找回申请，由管理员核实后重置。")
