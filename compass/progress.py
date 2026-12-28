# -*- coding: utf-8 -*-
"""Career Compass 学习打卡 / 进度追踪。

登录用户：打卡/已完成课程写入 PostgreSQL，按 cc_user_id 隔离。
游客：只存在当前 Streamlit 会话的 st.session_state：刷新/关闭页面即清空，不落库。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .database import ensure_schema, get_connection, is_database_configured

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


def _user_id() -> str | None:
    try:
        import streamlit as st

        return st.session_state.get("cc_user_id")
    except Exception:
        return None


def load_progress() -> dict:
    uid = _user_id()
    if uid and is_database_configured():
        try:
            ensure_schema()
            with get_connection() as conn:
                rows = conn.execute(
                    "SELECT study_date::text, COALESCE(study_time,''), course_id, minutes, COALESCE(note,'') "
                    "FROM cc_checkins WHERE user_id = %s ORDER BY id", (str(uid),)
                ).fetchall()
                done = conn.execute(
                    "SELECT course_id FROM cc_completed_courses WHERE user_id = %s", (str(uid),)
                ).fetchall()
            return {
                "checkins": [{"date": r[0], "time": r[1], "course_id": r[2], "minutes": r[3], "note": r[4]} for r in rows],
                "completed_courses": [r[0] for r in done],
            }
        except Exception:
            pass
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


def _invalidate_progress_cache() -> None:
    try:
        import streamlit as st

        st.session_state.pop("cc_ws_progress_cache", None)
    except Exception:
        pass


def record_checkin(course_id: str, minutes: int = 30, note: str = "", mark_completed: bool = False) -> dict:
    """记录今日打卡；登录用户写数据库，游客写会话。默认只记学习时长，不标记课程已完成。"""
    _invalidate_progress_cache()
    uid = _user_id()
    if uid and is_database_configured():
        ensure_schema()
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO cc_checkins (user_id, study_date, study_time, course_id, minutes, note) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (str(uid), date.today(), datetime.now().strftime("%H:%M"), course_id, int(max(1, minutes)), note.strip()),
            )
            if mark_completed and course_id:
                conn.execute(
                    "INSERT INTO cc_completed_courses (user_id, course_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                    (str(uid), course_id),
                )
        return load_progress()

    data = _store()
    data.setdefault("checkins", []).append({
        "date": date.today().isoformat(),
        "time": datetime.now().strftime("%H:%M"),
        "course_id": course_id,
        "minutes": int(max(1, minutes)),
        "note": note.strip(),
    })
    if mark_completed and course_id and course_id not in data.setdefault("completed_courses", []):
        data["completed_courses"].append(course_id)
    return data


def record_completion(course_id: str) -> dict:
    """不新增打卡记录，只把课程加入已完成列表。"""
    _invalidate_progress_cache()
    uid = _user_id()
    if uid and is_database_configured():
        ensure_schema()
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO cc_completed_courses (user_id, course_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (str(uid), course_id),
            )
        return load_progress()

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
