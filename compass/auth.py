# -*- coding: utf-8 -*-
"""Career Compass 账号登录：PostgreSQL 用户表 + 本地 PBKDF2 密码哈希。"""
from __future__ import annotations

import hashlib
import hmac
import secrets

from .database import ensure_schema, get_connection, is_database_configured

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


def register_user(username: str, password: str) -> tuple[bool, str]:
    """注册一个账号。返回 (成功, 提示信息)。"""
    name = (username or "").strip()
    if validate_username(name):
        return False, validate_username(name)
    if len(password or "") < 10 or len(password or "") > 15:
        return False, "密码长度需为 10–15 位"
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
    except Exception:
        return False, "注册失败：数据库连接异常，请稍后再试"


def authenticate(username: str, password: str) -> dict | None:
    """校验账号密码；成功返回 {id, username}，失败返回 None。"""
    if not is_database_configured():
        return None
    try:
        ensure_schema()
        with get_connection() as conn:
            row = conn.execute("SELECT id, username, password_hash FROM cc_users WHERE lower(username) = lower(%s)",
                               ((username or "").strip(),)).fetchone()
        if row and verify_password(password or "", row[2]):
            return {"id": str(row[0]), "username": row[1]}
    except Exception:
        return None
    return None


def set_login(user: dict) -> None:
    """切换到登录用户（清理上一个模式留下的会话数据）。"""
    st = _st()
    if st is not None:
        _clear_user_state(st)
        st.session_state["cc_user_id"] = str(user["id"])
        st.session_state["cc_username"] = user["username"]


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


def _st():
    try:
        import streamlit as st
        return st
    except Exception:
        return None
