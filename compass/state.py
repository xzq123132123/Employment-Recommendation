# -*- coding: utf-8 -*-
"""Career Compass 会话状态：个人画像与当前选中的就业方向。"""
from __future__ import annotations

import copy

import streamlit as st

from .database import load_profile_record, save_profile_record

DEFAULT_PROFILE = {
    "education": "本科",
    "major_id": "cs",
    "learned_courses": ["c001", "c002", "c003", "c004", "c005", "c006"],
    "skills": ["Python", "SQL", "数据结构"],
    "interests": ["技术研发", "人工智能"],
    "target_directions": [],
    "weekly_hours": 10,
    "target_weeks": 12,
}


def get_profile() -> dict:
    """返回当前会话的画像；首次进入时用「计算机科学与技术·本科」示例画像。"""
    if "compass_profile" not in st.session_state:
        loaded = None
        user_id = st.session_state.get("cc_user_id")
        if user_id:
            try:
                loaded = load_profile_record(str(user_id))
            except Exception:
                loaded = None
        st.session_state["compass_profile"] = loaded or copy.deepcopy(DEFAULT_PROFILE)
    return st.session_state["compass_profile"]


def save_profile(profile: dict) -> None:
    st.session_state["compass_profile"] = profile
    user_id = st.session_state.get("cc_user_id")
    if user_id:
        try:
            save_profile_record(str(user_id), profile)
        except Exception:
            pass


def reset_profile() -> None:
    save_profile(copy.deepcopy(DEFAULT_PROFILE))


def get_selected_direction() -> str | None:
    return st.session_state.get("compass_selected_direction")


def set_selected_direction(direction_id: str) -> None:
    st.session_state["compass_selected_direction"] = direction_id


def selected_or_top(profile: dict) -> str:
    """没有显式选择时，优先用画像里设置的第 1 个期望岗位，否则用推荐第 1 名方向。"""
    from .data import direction_by_id
    from .engine import top_directions

    sid = get_selected_direction()
    if sid:
        return sid
    for td in profile.get("target_directions") or []:
        if direction_by_id(td):
            return td
    top = top_directions(profile, 1)
    return top[0]["id"] if top else ""
