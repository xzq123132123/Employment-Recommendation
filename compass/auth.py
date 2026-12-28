# -*- coding: utf-8 -*-
"""Career Compass 账号登录：PostgreSQL 用户表 + 本地 PBKDF2 密码哈希。"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets

from .database import _secret, ensure_schema, get_connection, is_database_configured, log_admin_action

_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    """PBKDF2-SHA256 哈希，格式：pbkdf2_sha256$迭代次数$盐$哈希。"""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, expected = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(dk.hex(), expected)
    except Exception:
        return False


def validate_username(username: str) -> str | None:
    name = (username or "").strip()
    if len(name) < 10 or len(name) > 15:
        return "账号长度需为 10–15 个字符"
    if any(c.isspace() for c in name):
        return "账号不能包含空格"
    return None


def validate_password(password: str) -> str | None:
    if len(password or "") < 10 or len(password or "") > 15:
        return "密码长度需为 10–15 位"
    return None


def register_user(username: str, password: str) -> tuple[bool, str]:
    """注册一个账号。返回 (成功, 提示信息)。"""
    name = (username or "").strip()
    if validate_username(name):
        return False, validate_username(name)
    if validate_password(password):
        return False, validate_password(password)
    if not is_database_configured():
        return False, "未配置 DATABASE_URL，无法注册（仍可使用下方游客模式）"
    try:
        ensure_schema()
        with get_connection() as conn:
            row = conn.execute("SELECT id FROM cc_users WHERE lower(username) = lower(%s)", (name,)).fetchone()
            if row:
                return False, "这个账号已被注册，请换一个或直接登录"
            conn.execute("INSERT INTO cc_users (username, password_hash) VALUES (%s, %s)",
                         (name, hash_password(password)))
        return True, "注册成功，请到「登录」填写账号密码"
    except Exception as e:
        if "unique" in str(e).lower() or "duplicate" in str(e).lower():
            return False, "这个账号已被注册，请换一个或直接登录"
        return False, "注册失败：数据库连接异常，请稍后再试"


def authenticate(username: str, password: str) -> dict | None:
    """校验账号密码；成功返回 {id, username, is_admin}，失败返回 None。"""
    return authenticate_detail(username, password)[0]


def authenticate_detail(username: str, password: str) -> tuple[dict | None, str | None]:
    """与 authenticate 相同，但返回失败原因：账号错误 / 账号已停用。"""
    if not is_database_configured():
        return None, "未配置数据库，请使用下方游客模式"
    try:
        ensure_schema()
        with get_connection() as conn:
            row = conn.execute("SELECT id, username, password_hash, is_active, is_admin FROM cc_users WHERE lower(username) = lower(%s)",
                               ((username or "").strip(),)).fetchone()
        if not row or not verify_password(password or "", row[2]):
            return None, "账号或密码不正确，请再试一次"
        if not row[3]:
            return None, "该账号已被管理员停用，请联系管理员"
        with get_connection() as conn:
            conn.execute("UPDATE cc_users SET last_login_at = now() WHERE id = %s", (row[0],))
        return {"id": str(row[0]), "username": row[1], "is_admin": bool(row[4])}, None
    except Exception:
        return None, "数据库连接异常，请稍后再试"


def admin_login_configured() -> bool:
    return bool(_secret("ADMIN_PASSWORD") or os.environ.get("ADMIN_PASSWORD"))


def authenticate_admin(username: str, password: str) -> dict | None:
    """管理员登录：优先比对 Streamlit Secrets / 环境变量的 ADMIN_USERNAME + ADMIN_PASSWORD。"""
    expected_user = str(os.environ.get("ADMIN_USERNAME") or _secret("ADMIN_USERNAME") or "admin").strip()
    expected_pwd = str(os.environ.get("ADMIN_PASSWORD") or _secret("ADMIN_PASSWORD") or "")
    if expected_pwd and hmac.compare_digest((username or "").strip().encode("utf-8"), expected_user.encode("utf-8")) and hmac.compare_digest((password or "").encode("utf-8"), expected_pwd.encode("utf-8")):
        return {"id": "admin", "username": expected_user, "is_admin": True}

    user, _ = authenticate_detail(username, password)
    if user and user.get("is_admin"):
        return user
    return None


def reset_user_password(user_id: int, new_password: str, admin_username: str = "admin") -> tuple[bool, str]:
    """管理员重置某个注册账号的密码（只改哈希，不保存明文）。"""
    if validate_password(new_password):
        return False, validate_password(new_password)
    if not is_database_configured():
        return False, "未配置数据库"
    try:
        ensure_schema()
        with get_connection() as conn:
            row = conn.execute("SELECT username FROM cc_users WHERE id = %s", (int(user_id),)).fetchone()
            if not row:
                return False, "账号不存在"
            conn.execute("UPDATE cc_users SET password_hash = %s WHERE id = %s",
                         (hash_password(new_password), int(user_id)))
        try:
            log_admin_action(admin_username, "重置密码", int(user_id), row[0], "")
        except Exception:
            pass
        return True, f"已重置账号「{row[0]}」的密码"
    except Exception:
        return False, "密码重置失败：数据库连接异常"


def change_user_password(user_id: str, current_password: str, new_password: str) -> tuple[bool, str]:
    """登录用户自己修改密码：先验证当前密码，再保存新哈希。"""
    if validate_password(new_password):
        return False, validate_password(new_password)
    if not is_database_configured():
        return False, "未配置数据库"
    try:
        numeric_id = int(user_id)
    except (TypeError, ValueError):
        return False, "环境变量配置的管理员账号不支持在线修改密码，请在 Secrets / 环境变量中修改"
    try:
        ensure_schema()
        with get_connection() as conn:
            row = conn.execute("SELECT username, password_hash FROM cc_users WHERE id = %s", (numeric_id,)).fetchone()
            if not row:
                return False, "账号不存在"
            if not verify_password(current_password or "", row[1]):
                return False, "当前密码不正确"
            if verify_password(new_password, row[1]):
                return False, "新密码不能与当前密码相同"
            conn.execute("UPDATE cc_users SET password_hash = %s WHERE id = %s",
                         (hash_password(new_password), numeric_id))
        return True, f"✅ 账号「{row[0]}」的密码已修改，请用新密码重新登录"
    except Exception:
        return False, "密码修改失败：数据库连接异常"


def set_login(user: dict) -> None:
    """切换到登录用户（清理上一个模式留下的会话数据）。"""
    st = _st()
    if st is not None:
        _clear_user_state(st)
        st.session_state["cc_user_id"] = str(user["id"])
        st.session_state["cc_username"] = user["username"]
        if user.get("is_admin"):
            st.session_state["cc_is_admin"] = True


def set_guest() -> None:
    """进入游客模式：数据只在当前浏览器会话中，不写数据库。"""
    st = _st()
    if st is not None:
        _clear_user_state(st)
        st.session_state["cc_guest_mode"] = True


def logout() -> None:
    st = _st()
    if st is not None:
        _clear_user_state(st)


def _clear_user_state(st) -> None:
    """清掉上一个用户/游客留下的数据和控件状态，但保留访问口令标记。"""
    for key in list(st.session_state.keys()):
        if key != "cc_access_ok":
            st.session_state.pop(key, None)


def is_logged_in() -> bool:
    st = _st()
    return bool(st is not None and st.session_state.get("cc_user_id"))


def is_guest() -> bool:
    st = _st()
    return bool(st is not None and st.session_state.get("cc_guest_mode"))


def is_admin() -> bool:
    st = _st()
    return bool(st is not None and st.session_state.get("cc_is_admin"))


def _st():
    try:
        import streamlit as st
        return st
    except Exception:
        return None
