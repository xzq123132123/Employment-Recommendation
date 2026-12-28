# -*- coding: utf-8 -*-
"""长期记忆：从对话中提取「用户偏好」并长期保存（登录用户写数据库；游客用会话）。"""
from __future__ import annotations

import re

_PREF = re.compile(r"(?:我\s*)?(?:不(?:太)?喜欢|比较喜欢|更喜欢|喜欢|偏好|偏爱|倾向于|习惯)([^，。！？,.!?\n]{1,30})")


def extract_preferences(text: str) -> list[str]:
    """抽取句子里的学习偏好（如「我喜欢先看视频再动手」「我不喜欢纯理论」）。"""
    out = []
    for m in _PREF.finditer(text or ""):
        phrase = m.group(0).strip().lstrip("我").strip()
        if 2 <= len(phrase) <= 40 and phrase not in out:
            out.append(phrase)
    return out


def get_user_memories(user_id: str | None = None) -> list[dict]:
    """读长期记忆：登录查 cc_user_memory，游客读 st.session_state。"""
    try:
        import streamlit as st

        if user_id:
            from .database import is_database_configured, list_user_memories
            if is_database_configured():
                return list_user_memories(str(user_id))
            return list(st.session_state.get("cc_user_memories", []))
        return list(st.session_state.get("cc_user_memories", []))
    except Exception:
        return []


def remember_preferences(user_id: str | None, text: str) -> list[str]:
    """从用户一句话中抽偏好并持久化，返回本次新记住的偏好。"""
    prefs = extract_preferences(text)
    if not prefs:
        return []
    if user_id:
        from .database import is_database_configured, save_user_memory
        if is_database_configured():
            for p in prefs:
                save_user_memory(str(user_id), p, source="chat")
            try:
                import streamlit as st
                st.session_state.pop("cc_ws_mem_cache", None)
            except Exception:
                pass
            return prefs
    try:
        import streamlit as st
        memories = list(st.session_state.get("cc_user_memories", []))
        contents = {m.get("content") for m in memories if isinstance(m, dict)}
        for p in prefs:
            if p not in contents:
                memories.append({"key": p, "content": p, "source": "chat", "updated_at": ""})
        st.session_state["cc_user_memories"] = memories
    except Exception:
        pass
    return prefs


def memory_text(user_id: str | None) -> str:
    """供 prompt/界面使用的偏好摘要。"""
    ms = [str(m.get("content", "")).strip() for m in get_user_memories(user_id) if m.get("content")]
    return "；".join(ms[:8])
