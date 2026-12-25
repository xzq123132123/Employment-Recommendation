# -*- coding: utf-8 -*-
"""管理员后台：查看全部注册账号，停用 / 恢复账号。"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from compass.database import list_users_for_admin, set_user_active
from compass.ui import page_setup, sidebar_profile

page_setup("管理员后台", "🛡️")

if not st.session_state.get("cc_is_admin"):
    st.error("无权限访问：请先用管理员账号登录。")
    st.stop()

sidebar_profile()

st.markdown("# 🛡️ 管理员后台")
st.caption("查看 Career Compass 的全部注册账号，并管理账号状态。停用后该账号无法登录，数据会保留。")

if "admin_flash" in st.session_state:
    st.success(st.session_state.pop("admin_flash"))

users = list_users_for_admin()
total = len(users)
active_count = sum(1 for u in users if u["is_active"])
disabled_count = total - active_count
checkin_count = sum(int(u.get("checkins", 0) or 0) for u in users)

m1, m2, m3, m4 = st.columns(4)
m1.metric("注册账号", f"{total} 个")
m2.metric("正常使用", f"{active_count} 个")
m3.metric("已停用", f"{disabled_count} 个")
m4.metric("累计打卡", f"{checkin_count} 条")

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
                ok, msg = set_user_active(target["id"], False)
                if ok:
                    st.session_state["admin_flash"] = msg
                    st.rerun()
                st.error(msg)
        else:
            if st.button("✅ 恢复该账号", key="admin_toggle_active", type="primary", width="stretch"):
                ok, msg = set_user_active(target["id"], True)
                if ok:
                    st.session_state["admin_flash"] = msg
                    st.rerun()
                st.error(msg)
    with c2:
        st.caption("停用后：该账号无法登录，但个人画像、打卡记录和历史数据都会保留；恢复后可继续使用原账号登录。")
