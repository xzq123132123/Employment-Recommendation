# -*- coding: utf-8 -*-
"""Career Compass 学习打卡 / 进度追踪。

云端：配置 DATABASE_URL 后走 PostgreSQL（Streamlit Community Cloud Secrets）。
本地：未配置 DATABASE_URL 时退回 data/user_progress.json。
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

from .database import OWNER_ID, ensure_schema, get_connection, is_database_configured

PROGRESS_FILE = Path(__file__).resolve().parent.parent / "data" / "user_progress.json"


def _empty() -> dict:
    return {"checkins": [], "completed_courses": []}


def _load_json() -> dict:
    try:
        if PROGRESS_FILE.exists():
            data = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
            data.setdefault("checkins", [])
            data.setdefault("completed_courses", [])
            return data
    except Exception:
        pass
    return _empty()


def _save_json(data: dict) -> None:
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PROGRESS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, PROGRESS_FILE)


def load_progress() -> dict:
    if is_database_configured():
        try:
            ensure_schema()
            with get_connection() as conn:
                rows = conn.execute(
                    "SELECT study_date::text, COALESCE(study_time,''), course_id, minutes, COALESCE(note,'') "
                    "FROM cc_checkins WHERE user_id = %s ORDER BY id", (OWNER_ID,)
                ).fetchall()
                done = conn.execute(
                    "SELECT course_id FROM cc_completed_courses WHERE user_id = %s", (OWNER_ID,)
                ).fetchall()
            return {
                "checkins": [{"date": r[0], "time": r[1], "course_id": r[2], "minutes": r[3], "note": r[4]} for r in rows],
                "completed_courses": [r[0] for r in done],
            }
        except Exception:
            return _empty()
    return _load_json()


def save_progress(data: dict) -> None:
    """仅本地 JSON 模式使用；PostgreSQL 模式由 record_checkin 直接写入。"""
    if not is_database_configured():
        _save_json(data)


def record_checkin(course_id: str, minutes: int = 30, note: str = "") -> dict:
    """记录今日打卡，并返回更新后的进度。同一天同一门课可多次打卡。"""
    mins = int(max(1, minutes))
    if is_database_configured():
        ensure_schema()
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO cc_checkins (user_id, study_date, study_time, course_id, minutes, note) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (OWNER_ID, date.today(), datetime.now().strftime("%H:%M"), course_id, mins, note.strip()),
            )
            conn.execute(
                "INSERT INTO cc_completed_courses (user_id, course_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (OWNER_ID, course_id),
            )
        return load_progress()

    data = _load_json()
    entry = {"date": date.today().isoformat(), "time": datetime.now().strftime("%H:%M"),
             "course_id": course_id, "minutes": mins, "note": note.strip()}
    data.setdefault("checkins", []).append(entry)
    if course_id and course_id not in data.setdefault("completed_courses", []):
        data["completed_courses"].append(course_id)
    _save_json(data)
    return data


def record_completion(course_id: str) -> dict:
    """不新增打卡记录，只把课程加入已完成列表。"""
    if is_database_configured():
        ensure_schema()
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO cc_completed_courses (user_id, course_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (OWNER_ID, course_id),
            )
        return load_progress()

    data = _load_json()
    if course_id not in data.setdefault("completed_courses", []):
        data["completed_courses"].append(course_id)
    _save_json(data)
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
