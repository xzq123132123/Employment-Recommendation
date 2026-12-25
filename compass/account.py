# -*- coding: utf-8 -*-
"""账号自助功能：完整数据导出、注销账号（删除全部个人数据）。"""
from __future__ import annotations

import json
from datetime import datetime

from .database import ensure_schema, get_connection, is_database_configured


def _s(value):
    return str(value) if value is not None else None


def export_user_data(user_id: str) -> dict:
    """导出登录用户的全部个人数据（JSON 可序列化）。"""
    if not is_database_configured() or not user_id:
        return {}
    ensure_schema()
    with get_connection() as conn:
        u = conn.execute("SELECT id, username, created_at, last_login_at, is_admin FROM cc_users WHERE id = %s",
                         (int(user_id),)).fetchone()
        if not u:
            return {}
        prof = conn.execute("SELECT profile FROM cc_profiles WHERE user_id = %s", (str(user_id),)).fetchone()
        checks = conn.execute("SELECT study_date::text, COALESCE(study_time,''), course_id, minutes, COALESCE(note,'') "
                              "FROM cc_checkins WHERE user_id = %s ORDER BY id", (str(user_id),)).fetchall()
        done = conn.execute("SELECT course_id FROM cc_completed_courses WHERE user_id = %s", (str(user_id),)).fetchall()
        goal = conn.execute("SELECT goal FROM cc_learning_goals WHERE user_id = %s", (str(user_id),)).fetchone()
        runs = conn.execute("SELECT run_id, goal_text, status, decision_source, parsed, steps, result, evaluation, created_at "
                            "FROM cc_agent_runs WHERE user_id = %s ORDER BY id DESC LIMIT 100", (str(user_id),)).fetchall()
        msgs = conn.execute("SELECT conversation_id, role, content, created_at FROM cc_advisor_messages "
                            "WHERE user_id = %s ORDER BY id", (str(user_id),)).fetchall()
        feedback = conn.execute("SELECT conversation_id, message_index, rating, reason, question, answer_snippet, created_at "
                                "FROM cc_advisor_feedback WHERE user_id = %s ORDER BY id", (str(user_id),)).fetchall()
        memories = conn.execute("SELECT memory_key, content, source, updated_at FROM cc_user_memory "
                                "WHERE user_id = %s ORDER BY id", (str(user_id),)).fetchall()
    conv = {}
    for m in msgs:
        conv.setdefault(m[0], []).append({"role": m[1], "content": m[2], "created_at": _s(m[3])})
    return {
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "account": {"id": u[0], "username": u[1], "created_at": _s(u[2]), "last_login_at": _s(u[3]), "is_admin": bool(u[4])},
        "profile": prof[0] if prof else {},
        "checkins": [{"date": r[0], "time": r[1], "course_id": r[2], "minutes": r[3], "note": r[4]} for r in checks],
        "completed_courses": [r[0] for r in done],
        "learning_goal": goal[0] if goal else None,
        "agent_runs": [{"run_id": r[0], "goal_text": r[1], "status": r[2], "decision_source": r[3], "parsed": r[4],
                        "steps": r[5], "result": r[6], "evaluation": r[7], "created_at": _s(r[8])} for r in runs],
        "advisor_conversations": [{"conversation_id": k, "messages": v} for k, v in conv.items()],
        "advisor_feedback": [{"conversation_id": r[0], "message_index": r[1], "rating": r[2], "reason": r[3],
                              "question": r[4], "answer_snippet": r[5], "created_at": _s(r[6])} for r in feedback],
        "user_memory": [{"key": r[0], "content": r[1], "source": r[2], "updated_at": _s(r[3])} for r in memories],
    }


def delete_user_account(user_id: str, actor: str = "用户自助") -> tuple[bool, str]:
    """彻底注销：删除该账号和其下所有数据（不可恢复）。"""
    if not is_database_configured():
        return False, "未配置数据库"
    try:
        ensure_schema()
        with get_connection() as conn:
            row = conn.execute("SELECT username, is_admin FROM cc_users WHERE id = %s", (int(user_id),)).fetchone()
            if not row:
                return False, "账号不存在"
            if row[1]:
                return False, "管理员账号不能在这里删除"
            username = row[0]
            for table in ("cc_checkins", "cc_completed_courses", "cc_profiles", "cc_learning_goals",
                          "cc_agent_runs", "cc_advisor_messages", "cc_advisor_feedback", "cc_user_memory"):
                conn.execute(f"DELETE FROM {table} WHERE user_id = %s", (str(user_id),))
            conn.execute("DELETE FROM cc_password_reset_requests WHERE lower(username) = lower(%s)", (username,))
            conn.execute("DELETE FROM cc_users WHERE id = %s", (int(user_id),))
        try:
            from .database import log_admin_action
            log_admin_action(actor, "删除账号", int(user_id), username, "用户从账号设置永久删除账号")
        except Exception:
            pass
        return True, f"账号「{username}」及其全部数据已永久删除"
    except Exception:
        return False, "账号删除失败：数据库连接异常，请稍后再试"


def create_password_reset_request(username: str, note: str = "") -> tuple[bool, str]:
    """登录页「忘记密码」：登记找回申请，由管理员在后台核对后重置。

    放在 account 模块而不是 database：这样 Streamlit Cloud 热更新缓存了旧 database 模块时，
    主页仍能加载（不依赖顶层从 database import 新名字）。
    """
    name = (username or "").strip()
    if not name:
        return False, "请输入要找回的注册账号"
    if not is_database_configured():
        return False, "未配置数据库，无法提交找回申请"
    try:
        ensure_schema()
        with get_connection() as conn:
            row = conn.execute("SELECT id FROM cc_users WHERE lower(username) = lower(%s)", (name,)).fetchone()
            if not row:
                return False, "未找到这个账号，请确认账号填写正确"
            conn.execute("INSERT INTO cc_password_reset_requests (username, note) VALUES (%s, %s)",
                         (name, (note or "").strip()[:300]))
        return True, "✅ 找回申请已提交：管理员会在后台看到，并核对后为你重置密码"
    except Exception:
        return False, "提交失败：数据库连接异常，请稍后再试"


def list_password_reset_requests(limit: int = 100) -> list[dict]:
    if not is_database_configured():
        return []
    ensure_schema()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, username, note, status, created_at, handled_at FROM cc_password_reset_requests "
            "ORDER BY id DESC LIMIT %s", (int(max(1, limit)),)).fetchall()
    return [{"id": r[0], "username": r[1], "note": r[2], "status": r[3], "created_at": r[4], "handled_at": r[5]}
            for r in rows]


def mark_password_reset_request_done(request_id: int, admin_username: str = "admin") -> None:
    if not is_database_configured():
        return
    ensure_schema()
    with get_connection() as conn:
        row = conn.execute("SELECT username, note FROM cc_password_reset_requests WHERE id = %s",
                           (int(request_id),)).fetchone()
        conn.execute("UPDATE cc_password_reset_requests SET status = 'handled', handled_at = now() WHERE id = %s",
                     (int(request_id),))
    if row:
        try:
            from .database import log_admin_action
            log_admin_action(admin_username, "处理密码找回申请", None, row[0], f"申请 #{request_id}: {(row[1] or '')[:100]}")
        except Exception:
            pass


def change_user_password(user_id: str, current_password: str, new_password: str) -> tuple[bool, str]:
    """登录用户自己修改密码（验证当前密码后更新哈希）。"""
    from .auth import hash_password, validate_password, verify_password

    if validate_password(new_password):
        return False, validate_password(new_password)
    if not is_database_configured():
        return False, "未配置数据库"
    try:
        ensure_schema()
        with get_connection() as conn:
            row = conn.execute("SELECT username, password_hash FROM cc_users WHERE id = %s", (int(user_id),)).fetchone()
            if not row:
                return False, "账号不存在"
            if not verify_password(current_password or "", row[1]):
                return False, "当前密码不正确"
            if verify_password(new_password, row[1]):
                return False, "新密码不能与当前密码相同"
            conn.execute("UPDATE cc_users SET password_hash = %s WHERE id = %s",
                         (hash_password(new_password), int(user_id)))
        return True, f"✅ 账号「{row[0]}」的密码已修改，请用新密码重新登录"
    except Exception:
        return False, "密码修改失败：数据库连接异常"
