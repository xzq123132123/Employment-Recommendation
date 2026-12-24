# -*- coding: utf-8 -*-
"""Career Compass 学习打卡 / 进度追踪（访客会话级，不落库）。

大多数访客只用一次，所以画像、打卡、已完成课程都只存在当前 Streamlit 会话的
st.session_state 里：刷新/关闭页面即清空，不同访客互不可见。
服务端设置（如 DeepSeek API Key）仍读 PostgreSQL 的 app_settings 表。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

_MEMORY = {"checkins": [], "completed_courses": []}


def _empty() -> dict:
    return {"checkins": [], "completed_courses": []}


def _store() -> dict:
    """优先用 Streamlit 会话状态；没有 ScriptRunContext 时（单元测试）用进程内存。"""
    try:
        import streamlit as st

        if "cc_progress" not in st.session_state:
            st.session_state["cc_progress"] = _empty()
        return st.session_state["cc_progress"]
    except Exception:
        return _MEMORY


def load_progress() -> dict:
    return _store()


def save_progress(data: dict) -> None:
    try:
        import streamlit as st

        st.session_state["cc_progress"] = data
    except Exception:
        _MEMORY.clear()
        _MEMORY.update(data)


def reset_progress() -> None:
    try:
        import streamlit as st

        st.session_state["cc_progress"] = _empty()
    except Exception:
        _MEMORY.clear()
        _MEMORY.update(_empty())


def record_checkin(course_id: str, minutes: int = 30, note: str = "") -> dict:
    """记录今日打卡（仅当前访客的会话内）。同一天同一门课可多次打卡。"""
    data = _store()
    data.setdefault("checkins", []).append({
        "date": date.today().isoformat(),
        "time": datetime.now().strftime("%H:%M"),
        "course_id": course_id,
        "minutes": int(max(1, minutes)),
        "note": note.strip(),
    })
    if course_id and course_id not in data.setdefault("completed_courses", []):
        data["completed_courses"].append(course_id)
    return data


def record_completion(course_id: str) -> dict:
    """不新增打卡记录，只把课程加入已完成列表。"""
    data = _store()
    if course_id not in data.setdefault("completed_courses", []):
        data["completed_courses"].append(course_id)
    return data


def _date_from_str(s: str):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None


def get_stats(progress: dict | None = None) -> dict:
    data = progress or load_progress()
    checkins = data.get("checkins", [])
    dates = sorted({c.get("date") for c in checkins if c.get("date")})
    date_objs = [d for d in (_date_from_str(x) for x in dates) if d]
    total_minutes = sum(int(c.get("minutes", 0) or 0) for c in checkins)
    total_checkins = len(checkins)
    active_days = len(dates)

    # 连续打卡：今天有打卡就从今天往前数；今天没有就从昨天往前数
    streak = 0
    if date_objs:
        today = date.today()
        cursor = today if today in date_objs else today - timedelta(days=1)
        ds = set(date_objs)
        while cursor in ds:
            streak += 1
            cursor -= timedelta(days=1)

    last7 = []
    today = date.today()
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        last7.append({"date": d.isoformat(), "label": f"{d.month}/{d.day}", "checked": d in date_objs})

    return {"total_checkins": total_checkins, "total_minutes": total_minutes,
            "active_days": active_days, "streak": streak, "last7": last7,
            "completed_courses": data.get("completed_courses", [])}
