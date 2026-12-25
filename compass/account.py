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
    }


def delete_user_account(user_id: str) -> tuple[bool, str]:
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
                          "cc_agent_runs", "cc_advisor_messages"):
                conn.execute(f"DELETE FROM {table} WHERE user_id = %s", (str(user_id),))
            conn.execute("DELETE FROM cc_password_reset_requests WHERE lower(username) = lower(%s)", (username,))
            conn.execute("DELETE FROM cc_users WHERE id = %s", (int(user_id),))
        return True, f"账号「{username}」及其全部数据已永久删除"
    except Exception:
        return False, "账号删除失败：数据库连接异常，请稍后再试"
