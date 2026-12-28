# -*- coding: utf-8 -*-
"""管理员后台：查看全部注册账号、用户详情，停用 / 恢复账号、重置密码、导出数据、删除账号并查看操作日志。"""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from compass.auth import reset_user_password
from compass.account import (delete_user_account, export_user_data, list_password_reset_requests,
                              mark_password_reset_request_done)
from compass.database import list_admin_logs, list_users_for_admin, set_user_active
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("管理员后台", "🛡️")

if not st.session_state.get("cc_is_admin"):
    st.error("无权限访问：请先用管理员账号登录。")
    st.stop()

sidebar_profile()

compact_header("CAREER COMPASS · 管理员后台", "🛡️ 管理员后台",
               "管理全部注册账号状态、处理密码找回申请、查看用户规划详情与操作审计日志。",
               ["👥 账号管理", "🔑 密码找回", "📜 审计日志"])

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
status_filter = st.selectbox("状态筛选", ["全部状态", "🟢 正常", "🔴 已停用"], key="admin_status_filter")
view = [u for u in users if not search or search in str(u["username"]).lower()]
if status_filter == "🟢 正常":
    view = [u for u in view if u["is_active"]]
elif status_filter == "🔴 已停用":
    view = [u for u in view if not u["is_active"]]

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
    st.download_button("⬇️ 导出当前账号列表 CSV", data=pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig"),
                       file_name="career_compass_accounts.csv", mime="text/csv", key="admin_download_accounts")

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

    _detail = export_user_data(str(target["id"])) or {}
    _profile = _detail.get("profile") or {}
    _goal = _detail.get("learning_goal")
    _runs = _detail.get("agent_runs") or []
    with st.expander(f"👤 查看该用户详情（画像 / 学习目标 / Agent 运行 {len(_runs)} 条）", expanded=False):
        st.caption("仅管理员可见；如涉及用户隐私，请按你的数据制度使用。")
        st.markdown(f"**画像**：{_profile.get('education', '未填')} · 专业 {_profile.get('major_id', '未选')} · 每周 {_profile.get('weekly_hours', '—')} 小时")
        if _goal:
            st.markdown(f"**当前学习目标**：{_goal.get('goal_text', '')} · {_goal.get('direction_name', '')} · {_goal.get('target_weeks', '')} 周 / 每周 {_goal.get('weekly_hours', '')} 小时 · 第 {_goal.get('version', 1)} 版")
        else:
            st.caption("该用户未设置学习目标。")
        if _runs:
            for _r in _runs[:5]:
                st.caption(f"· {_r.get('goal_text', '')} · {_r.get('status', '')} · {_r.get('decision_source', '')} · {len(_r.get('steps', []))} 步")
        else:
            st.caption("暂无 Agent 运行记录。")
        st.download_button("⬇️ 导出该用户全部数据 JSON", data=json.dumps(_detail, ensure_ascii=False, indent=2).encode("utf-8"),
                           file_name=f"career_compass_user_{target['username']}.json", mime="application/json",
                           key=f"admin_download_user_{target['id']}")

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

    st.markdown("### 🗑️ 删除账号（管理员）")
    st.caption("永久删除该用户的账号、画像、打卡、学习目标、Agent 运行记录和 AI 对话，无法恢复。")
    del_confirm = st.text_input("输入该账号的账号名以确认删除", key=f"admin_delete_confirm_{target['id']}")
    if st.button("永久删除该账号", key="admin_delete_account", type="primary",
                 disabled=(del_confirm.strip() != target["username"]), width="stretch"):
        ok, msg = delete_user_account(str(target["id"]), actor=admin_name)
        if ok:
            st.session_state["admin_flash"] = msg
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
