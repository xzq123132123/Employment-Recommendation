# -*- coding: utf-8 -*-
"""目标学习 Agent：目标 → 可行性诊断 → 周计划 → 复盘 → 自动重排。"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta

from .engine import build_learning_plan, next_courses, recommend_directions


def _as_date(value) -> date:
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def _match(profile: dict, direction_id: str) -> dict:
    recs = recommend_directions(profile)
    return next((r for r in recs if r["id"] == direction_id), recs[0])


def _min_weekly_for_target(profile: dict, direction_id: str, target_weeks: int, total: int) -> int | None:
    """二分找在目标周数内完成所需的最小每周小时数（考虑每门课至少 1 周的取整）。"""
    if total <= 0:
        return 0
    hi = max(1, total)
    if build_learning_plan(dict(profile, weekly_hours=hi), direction_id)["estimated_weeks"] > target_weeks:
        return None
    lo = 1
    while lo < hi:
        mid = (lo + hi) // 2
        if build_learning_plan(dict(profile, weekly_hours=mid), direction_id)["estimated_weeks"] <= target_weeks:
            hi = mid
        else:
            lo = mid + 1
    return lo


def build_goal_plan(profile: dict, direction_id: str, target_weeks: int, weekly_hours: int,
                    goal_text: str = "") -> dict:
    """把一句目标拆成可执行的周计划，并先做可行性诊断。"""
    rec = _match(profile, direction_id)
    target_weeks = max(1, int(target_weeks))
    weekly_hours = max(1, int(weekly_hours))
    p = dict(profile, weekly_hours=weekly_hours)
    plan = build_learning_plan(p, direction_id)
    total = int(plan["total_hours"])
    est = int(plan["estimated_weeks"])
    feasible = est <= target_weeks
    min_feasible_weeks = build_learning_plan(dict(profile, weekly_hours=max(1, total)), direction_id)["estimated_weeks"] if total else 0
    required = _min_weekly_for_target(profile, direction_id, target_weeks, total)

    if total == 0:
        verdict = "✅ 这个方向的课程你已经全部学过，可以直接进入求职冲刺。"
    elif feasible:
        verdict = f"✅ 目标可行：按每周 {weekly_hours} 小时预计 {est} 周完成，目标周期还留 {target_weeks - est} 周缓冲。"
    elif required is None:
        verdict = (f"⚠️ 目标偏紧：当前还有 {plan['pending_count']} 门待学课程，每门至少排 1 周，"
                   f"即使每周投入很多，最少也需要 {min_feasible_weeks} 周。按你现在每周 {weekly_hours} 小时，"
                   f"建议把目标周期改为 {est} 周，或先去个人画像把已学课程补上。")
    else:
        verdict = (f"⚠️ 目标偏紧：待学 {total} 学时，按每周 {weekly_hours} 小时需 {est} 周，"
                   f"超过目标 {target_weeks} 周。建议把每周投入提高到约 {required} 小时，或把周期改为 {est} 周。")

    stages = []
    for s in (1, 2, 3, 4):
        rows = [r for r in plan["rows"] if r["stage"] == s]
        if rows:
            stages.append({
                "stage": s,
                "name": rows[0]["stage_name"],
                "start": rows[0]["week_start"],
                "end": rows[-1]["week_end"],
                "count": len(rows),
                "hours": sum(int(r["hours"]) for r in rows),
            })

    rows = [{"week_start": r["week_start"], "week_end": r["week_end"], "week_range": r["week_range"],
             "course": r["course"], "stage": r["stage"], "stage_name": r["stage_name"],
             "hours": r["hours"]} for r in plan["rows"]]

    trace = [
        "① 读取个人画像与已学课程",
        f"② 对 {rec['name']} 做四维匹配度与技能缺口分析",
        "③ 调用学习计划引擎，按周学时排期",
        "④ 评估目标可行性并生成行动建议",
    ]
    return {
        "goal_text": (goal_text or "").strip() or f"{target_weeks} 周内完成 {rec['name']} 学习目标",
        "direction_id": direction_id,
        "direction_name": rec["name"],
        "icon": rec.get("icon", "🎯"),
        "target_weeks": target_weeks,
        "weekly_hours": weekly_hours,
        "total_hours": total,
        "estimated_weeks": est,
        "required_weekly": required,
        "min_feasible_weeks": min_feasible_weeks,
        "feasible": feasible,
        "verdict": verdict,
        "match_score": rec["total_score"],
        "missing_skills": list(rec.get("missing_skills", [])),
        "stages": stages,
        "plan_rows": rows,
        "trace": trace,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def start_goal(draft: dict, today: date | None = None) -> dict:
    """确认开始执行：记录开始日期，冻结一版计划快照。"""
    d = dict(draft)
    today = today or date.today()
    d["start_date"] = today.isoformat()
    d["start_ts"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    d["status"] = "active"
    d["version"] = 1
    d["replan_count"] = 0
    d["initial_total_hours"] = int(draft.get("total_hours", 0))
    d["plan_snapshot"] = list(draft.get("plan_rows", []))
    return d


def review_goal(goal: dict, profile: dict, progress: dict, today: date | None = None) -> dict:
    """Agent 复盘：比较时间进度与实际投入，产出状态与下一行动。"""
    today = today or date.today()
    start = _as_date(goal.get("start_date", today.isoformat()))
    days = max(0, (today - start).days)
    target_weeks = max(1, int(goal.get("target_weeks", 12)))
    elapsed_weeks = days // 7
    current_week = min(target_weeks, days // 7 + 1)
    total_hours = max(1, int(goal.get("initial_total_hours") or goal.get("total_hours", 1)))

    since = start.isoformat()
    checkins = [c for c in progress.get("checkins", []) if str(c.get("date", "")) >= since]
    actual_minutes = sum(int(c.get("minutes", 0) or 0) for c in checkins)
    actual_hours = round(actual_minutes / 60, 1)
    plan_now = build_learning_plan(dict(profile, weekly_hours=goal.get("weekly_hours", 10)), goal.get("direction_id", ""))
    remaining_hours = int(plan_now["total_hours"])
    completed_hours = max(0, total_hours - remaining_hours)
    progress_pct = min(100.0, round(completed_hours / total_hours * 100, 1))
    time_pct = min(100.0, round(days / (target_weeks * 7) * 100, 1)) if days else 0.0
    gap = round(time_pct - progress_pct, 1)

    if days == 0 and actual_hours == 0:
        status = "刚启动"
    elif days >= target_weeks * 7 and progress_pct < 100:
        status = "已到期限"
    elif gap > 10:
        status = "落后"
    elif gap < -10:
        status = "领先"
    else:
        status = "正常"

    snapshot = goal.get("plan_snapshot") or goal.get("plan_rows", [])
    now_rows = [r for r in snapshot if r.get("week_start", 99) <= current_week <= r.get("week_end", 0)]
    nexts = next_courses(profile, goal.get("direction_id", ""), 2)
    next_names = [c["name"] for c in nexts]
    days_left = max(0, target_weeks * 7 - days)
    weeks_left = max(1, math.ceil(days_left / 7))

    if status == "落后":
        need_weekly = max(1, math.ceil(max(0, remaining_hours) / weeks_left))
        advice = (f"⏱️ 已过 {days} 天（时间进度 {time_pct:.0f}%），已完成 {completed_hours} 学时（进度 {progress_pct:.0f}%），已投入 {actual_hours} 小时。"
                  f"建议把每周投入提高到约 {need_weekly} 小时，并优先补 {('、'.join(goal.get('missing_skills', [])[:2]) or '下一门未学课程')}。")
    elif status == "已到期限":
        advice = "📅 已到目标期限。可以让 Agent 重新排一版计划，或调整目标周期后继续。"
    elif completed_hours == 0:
        first = next_names[0] if next_names else "下一门课"
        advice = f"计划已就绪，第一步先学《{first}》。完成后去「学习打卡」记录，Agent 会自动更新复盘。"
    else:
        advice = f"👍 节奏{status}：已完成 {completed_hours} 学时，目标进度 {progress_pct:.0f}%，已投入 {actual_hours} 小时。接下来继续《{next_names[0] if next_names else '阶段课程'}》。"

    return {
        "days": days, "elapsed_weeks": elapsed_weeks, "current_week": current_week,
        "actual_hours": actual_hours, "completed_hours": completed_hours, "remaining_hours": remaining_hours,
        "progress_pct": progress_pct, "time_pct": time_pct,
        "gap": gap, "status": status, "advice": advice,
        "current_courses": [r["course"] for r in now_rows][:5],
        "next_courses": next_names, "weeks_left": weeks_left,
    }


def replan_goal(goal: dict, profile: dict, today: date | None = None) -> tuple[dict, str]:
    """Agent 自动重排：用剩余周数和剩余课程重新计算每周节奏。"""
    today = today or date.today()
    days = max(0, (today - _as_date(goal.get("start_date", today.isoformat()))).days)
    elapsed_weeks = days // 7
    target_weeks = max(1, int(goal.get("target_weeks", 12)))
    weeks_left = max(1, target_weeks - elapsed_weeks)
    p = dict(profile, weekly_hours=goal.get("weekly_hours", 10))
    rem = build_learning_plan(p, goal.get("direction_id", ""))
    total_left = int(rem["total_hours"])
    if total_left == 0:
        return dict(goal, version=int(goal.get("version", 1)) + 1), "🎉 剩余课程已全部完成，无需重排。"

    new_weekly = _min_weekly_for_target(profile, goal.get("direction_id", ""), weeks_left, total_left)
    if new_weekly is None:
        min_weeks = build_learning_plan(dict(profile, weekly_hours=max(1, total_left)), goal.get("direction_id", ""))["estimated_weeks"]
        new_goal = dict(goal, version=int(goal.get("version", 1)) + 1,
                        replan_count=int(goal.get("replan_count", 0)) + 1, replanned_at=today.isoformat())
        return new_goal, (f"⚠️ 剩余 {total_left} 学时 / {weeks_left} 周：当前还有 {rem['pending_count']} 门待学课，"
                          f"按课程排期最少需要 {min_weeks} 周。建议把目标周期改为至少 {min_weeks} 周，再点一次重新规划。")
    p["weekly_hours"] = new_weekly
    newplan = build_learning_plan(p, goal.get("direction_id", ""))
    new_goal = dict(goal)
    if "initial_total_hours" not in new_goal:
        new_goal["initial_total_hours"] = int(goal.get("total_hours", total_left))
    new_goal["weekly_hours"] = new_weekly
    new_goal["estimated_weeks"] = int(newplan["estimated_weeks"])
    new_goal["remaining_hours"] = total_left
    new_goal["version"] = int(goal.get("version", 1)) + 1
    new_goal["replan_count"] = int(goal.get("replan_count", 0)) + 1
    new_goal["replanned_at"] = today.isoformat()
    week_offset = elapsed_weeks
    shifted_rows = []
    for r in newplan["rows"]:
        ws = int(r["week_start"]) + week_offset
        we = int(r["week_end"]) + week_offset
        shifted_rows.append({
            "week_start": ws, "week_end": we, "week_range": f"第 {ws}–{we} 周",
            "course": r["course"], "stage": r["stage"], "stage_name": r["stage_name"], "hours": r["hours"],
        })
    stages = []
    for s in (1, 2, 3, 4):
        srows = [r for r in shifted_rows if r["stage"] == s]
        if srows:
            stages.append({
                "stage": s, "name": srows[0]["stage_name"],
                "start": srows[0]["week_start"], "end": srows[-1]["week_end"],
                "count": len(srows), "hours": sum(int(r["hours"]) for r in srows),
            })
    new_goal["stages"] = stages
    new_goal["plan_rows"] = shifted_rows
    new_goal["plan_snapshot"] = list(shifted_rows)
    message = (f"🔄 Agent 已重新规划：剩余 {total_left} 学时 / {weeks_left} 周，"
               f"每周投入从 {goal.get('weekly_hours', 10)} 小时调整为 {new_weekly} 小时，预计 {newplan['estimated_weeks']} 周完成。")
    return new_goal, message


def auto_review_after_checkin(goal: dict | None, profile: dict, progress: dict,
                              today: date | None = None) -> dict:
    """学习打卡后自动复盘：落后就自动重排，其他状态只记录本次复盘。

    返回 {goal, review, replanned, message}；调用方负责把 goal 写回 session/DB。
    这就是「打卡 → 复盘 → 判断 → 重排 → 通知」的自动闭环入口。
    """
    if not goal or goal.get("status") != "active":
        return {"goal": goal, "review": None, "replanned": False, "message": ""}
    today = today or date.today()
    rev = review_goal(goal, profile, progress, today=today)
    old_ver = int(goal.get("version", 1))
    if rev["status"] == "落后":
        new_goal, replan_msg = replan_goal(goal, profile, today=today)
        message = f"🤖 Agent 已自动复盘：检测到进度落后。{replan_msg}"
        replanned = int(new_goal.get("version", 1)) > old_ver
    else:
        new_goal = dict(goal)
        message = f"🤖 Agent 已自动复盘：{rev['status']}。{rev['advice']}"
        replanned = False
    new_goal = dict(new_goal)
    new_goal["last_auto_review"] = today.isoformat()
    new_goal["last_review_status"] = rev["status"]
    new_goal["last_auto_message"] = message
    return {"goal": new_goal, "review": rev, "replanned": replanned, "message": message}
