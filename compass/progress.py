# -*- coding: utf-8 -*-
"""Career Compass 学习打卡 / 进度追踪的本地持久化（JSON 文件）。"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

PROGRESS_FILE = Path(__file__).resolve().parent.parent / "data" / "user_progress.json"


def _empty() -> dict:
    return {"checkins": [], "completed_courses": []}


def load_progress() -> dict:
    try:
        if PROGRESS_FILE.exists():
            data = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
            data.setdefault("checkins", [])
            data.setdefault("completed_courses", [])
            return data
    except Exception:
        pass
    return _empty()


def save_progress(data: dict) -> None:
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PROGRESS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, PROGRESS_FILE)


def record_checkin(course_id: str, minutes: int = 30, note: str = "") -> dict:
    """记录今日打卡，并返回更新后的进度。同一天同一门课可多次打卡。"""
    data = load_progress()
    entry = {
        "date": date.today().isoformat(),
        "time": datetime.now().strftime("%H:%M"),
        "course_id": course_id,
        "minutes": int(max(1, minutes)),
        "note": note.strip(),
    }
    data.setdefault("checkins", []).append(entry)
    if course_id and course_id not in data.setdefault("completed_courses", []):
        data["completed_courses"].append(course_id)
    save_progress(data)
    return data


def record_completion(course_id: str) -> dict:
    """不新增打卡记录，只把课程加入已完成列表。"""
    data = load_progress()
    if course_id not in data.setdefault("completed_courses", []):
        data["completed_courses"].append(course_id)
    save_progress(data)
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
