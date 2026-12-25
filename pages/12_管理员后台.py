# -*- coding: utf-8 -*-
"""管理员后台：查看全部注册账号，停用 / 恢复账号、重置密码，并查看操作日志。"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from compass.auth import reset_user_password
from compass.account import list_password_reset_requests, mark_password_reset_request_done
from compass.database import list_admin_logs, list_users_for_admin, set_user_active
from compass.ui import page_setup, sidebar_profile

page_setup("管理员后台", "🛡️")

if not st.session_state.get("cc_is_admin"):
    st.error("无权限访问：请先用管理员账号登录。")
    st.stop()

sidebar_profile()

st.markdown("# 🛡️ 管理员后台")
st.caption("查看 Career Compass 的全部注册账号，并管理账号状态。停用后该账号无法登录，数据会保留；可处理密码找回申请、重置密码，所有管理操作都会记入操作日志。")

if "admin_flash" in st.session_state:
    st.success(st.session_state.pop("admin_flash"))

users = list_users_for_admin()
admin_name = str(st.session_state.get("cc_username", "admin"))
reset_reqs = list_password_reset_requests(100)
pending_reset = sum(1 for r in reset_reqs if r.get("status") == "pending")
total = len(users)
active_count = sum(1 for u in users if u["is_active"])
disabled_count = total - active_count
checkin_count = sum(int(u.get("checkins", 0) or 0) for u in users)

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("注册账号", f"{total} 个")
m2.metric("正常使用", f"{active_count} 个")
m3.metric("已停用", f"{disabled_count} 个")
m4.metric("累计打卡", f"{checkin_count} 条")
m5.metric("待处理找回", f"{pending_reset} 条")
if pending_reset:
    st.warning(f"📬 有 {pending_reset} 条密码找回申请待处理，请到下方「密码找回申请」查看。")

st.markdown("### 📋 全部注册账号")

search = st.text_input("搜索账号", placeholder="输入账号关键词…", key="admin_user_search").strip().lower()
view = [u for u in users if not search or search in str(u["username"]).lower()]

if not view:
    st.info("没有找到匹配的账号。")
else:
    def _fmt(dt):
        return dt.strftime("%Y-%m-%d %H:%M") if dt else "—"

    rows = [{
        "ID": u["id"],
        "账号": u["username"],
        "状态": "🟢 正常" if u["is_active"] else "🔴 已停用",
        "注册时间": _fmt(u.get("created_at")),
        "最近登录": _fmt(u.get("last_login_at")),
        "累计打卡": int(u.get("checkins", 0) or 0),
        "已学课程": int(u.get("completed_courses", 0) or 0),
        "AI 对话": int(u.get("advisor_messages", 0) or 0),
        "学习目标": int(u.get("learning_goals", 0) or 0),
        "Agent 运行": int(u.get("agent_runs", 0) or 0),
    } for u in view]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, height=min(480, 44 + 36 * len(rows)))

    st.markdown("### ⚙️ 账号管理")
    by_id = {u["id"]: u for u in view}
    selected = st.selectbox(
        "选择要操作的账号",
        options=list(by_id),
        format_func=lambda i: f"#{i} · {by_id[i]['username']} · {'正常' if by_id[i]['is_active'] else '已停用'}",
        key="admin_select_user",
    )
    target = by_id[selected]
    st.caption(f"当前选择：**{target['username']}**（ID {target['id']}）· 当前状态：{'🟢 正常' if target['is_active'] else '🔴 已停用'}")

    c1, c2 = st.columns([1, 2])
    with c1:
        if target["is_active"]:
            if st.button("🚫 停用该账号", key="admin_toggle_active", type="primary", width="stretch"):
                ok, msg = set_user_active(target["id"], False, admin_name)
                if ok:
                    st.session_state["admin_flash"] = msg
                    st.rerun()
                st.error(msg)
        else:
            if st.button("✅ 恢复该账号", key="admin_toggle_active", type="primary", width="stretch"):
                ok, msg = set_user_active(target["id"], True, admin_name)
                if ok:
                    st.session_state["admin_flash"] = msg
                    st.rerun()
                st.error(msg)
    with c2:
        st.caption("停用后：该账号无法登录，但个人画像、打卡记录和历史数据都会保留；恢复后可继续使用原账号登录。")

    st.markdown("### 🔑 重置账号密码")
    with st.form("admin_reset_pwd_form"):
        new_pwd = st.text_input("新密码（10–15 位）", type="password", key="admin_reset_pwd")
        new_pwd2 = st.text_input("确认新密码", type="password", key="admin_reset_pwd2")
        do_reset = st.form_submit_button("重置该账号的密码", width="stretch")
    if do_reset:
        if new_pwd != new_pwd2:
            st.error("两次输入的新密码不一致")
        else:
            ok, msg = reset_user_password(target["id"], new_pwd, admin_name)
            if ok:
                st.session_state["admin_flash"] = msg + "，请把新密码告知该用户"
                st.rerun()
            st.error(msg)

st.markdown("---")
st.markdown("### 📬 密码找回申请")
if not reset_reqs:
    st.info("暂无密码找回申请。用户在登录页提交「忘记密码」申请后会出现在这里。")
else:
    req_rows = [{
        "ID": r["id"], "账号": r["username"], "备注": r.get("note", ""),
        "状态": "⏳ 待处理" if r.get("status") == "pending" else "✅ 已处理",
        "提交时间": str(r.get("created_at", ""))[:16],
    } for r in reset_reqs]
    st.dataframe(pd.DataFrame(req_rows), width="stretch", hide_index=True, height=min(240, 44 + 34 * len(req_rows)))
    pending = [r for r in reset_reqs if r.get("status") == "pending"]
    if pending:
        pick = st.selectbox("选择要标记的申请", options=[r["id"] for r in pending],
                            format_func=lambda i: f"#{i} · {next(r['username'] for r in pending if r['id']==i)}")
        if st.button("标记为已处理", key="admin_handle_reset_req"):
            mark_password_reset_request_done(pick, admin_name)
            st.session_state["admin_flash"] = "已把密码找回申请标记为已处理。请在「重置账号密码」里为用户设置新密码。"
            st.rerun()

st.markdown("---")
st.markdown("### 📜 管理员操作记录")
logs = list_admin_logs(200)
if not logs:
    st.info("还没有管理员操作记录。停用、恢复账号或重置密码后，这里会出现记录。")
else:
    log_rows = [{
        "时间": lg["created_at"].strftime("%Y-%m-%d %H:%M") if lg.get("created_at") else "—",
        "管理员": lg["admin_username"],
        "操作": lg["action"],
        "账号": lg["target_username"] or f"ID {lg['target_user_id']}",
        "详情": lg.get("detail") or "",
    } for lg in logs]
    st.dataframe(pd.DataFrame(log_rows), width="stretch", hide_index=True, height=min(360, 44 + 34 * len(log_rows)))
