# -*- coding: utf-8 -*-
"""Career Compass 推荐引擎：专业/学历/已学内容 → 就业方向 → 学习路线。"""
from __future__ import annotations

import math

from .data import (
    all_education_options,
    course_by_id,
    courses_for_direction,
    direction_by_id,
    load_courses,
    load_directions,
    load_majors,
    major_by_id,
)

EDU_ORDER = {"大专": 1, "本科": 2, "硕士": 3, "博士": 4}
WEIGHTS = {"major": 0.30, "knowledge": 0.30, "education": 0.30, "interest": 0.10}
STAGE_META = {
    1: {"name": "基础奠基", "icon": "🧱", "desc": "打牢专业基础，建立知识框架"},
    2: {"name": "核心进阶", "icon": "🧠", "desc": "学方向核心课，练关键技能"},
    3: {"name": "项目实战", "icon": "🛠️", "desc": "做拿得出手的项目，写进简历"},
    4: {"name": "求职冲刺", "icon": "🚀", "desc": "面试准备、作品集与复盘"},
}


def _edu_score(education: str, min_education: str) -> float:
    """学历门槛：达标 100，差一档 55，差两档及以上 20。"""
    user = EDU_ORDER.get(education, 2)
    need = EDU_ORDER.get(min_education, 1)
    if user >= need:
        return 100.0
    gap = need - user
    return 55.0 if gap == 1 else 20.0


def _interest_score(interests: list[str], category: str) -> float:
    """兴趣方向：选中类别 100，未填 60（中性），选了其他 25。"""
    if not interests:
        return 60.0
    return 100.0 if category in interests else 25.0


def get_covered_skills(profile: dict) -> set[str]:
    """已学课程带来的技能 + 自评技能。"""
    covered = set(profile.get("skills", []))
    for cid in profile.get("learned_courses", []):
        c = course_by_id(cid)
        if c:
            covered.update(c.get("skills", []))
    return covered


def score_direction(profile: dict, direction: dict) -> dict:
    """给单个方向打分，返回分数拆解与解释（启发式，不是官方测评）。"""
    major = major_by_id(profile.get("major_id", "")) or {}
    major_fit = float(major.get("direction_fit", {}).get(direction["id"], 20))
    core = set(direction.get("core_skills", []))

    learned_skills = set()
    for cid in profile.get("learned_courses", []):
        c = course_by_id(cid)
        if c:
            learned_skills.update(c.get("skills", []))
    self_skills = set(profile.get("skills", []))
    all_covered = learned_skills | self_skills

    matched = sorted(core & all_covered)
    missing = sorted(core - all_covered)
    core_n = len(core) or 1
    course_cov = len(core & learned_skills) / core_n
    self_cov = len(core & self_skills) / core_n
    union_cov = len(core & all_covered) / core_n
    # 兼顾系统学课与简历/自评技能：避免仅填技能未手动勾课时知识分被腰斩
    knowledge_score = round(max(0.7 * course_cov + 0.3 * self_cov, 0.85 * union_cov) * 100, 1)

    edu_score = _edu_score(profile.get("education", "本科"), direction.get("min_education", "大专"))
    is_target = direction["id"] in (profile.get("target_directions") or [])
    interest_score = 100.0 if is_target else _interest_score(profile.get("interests", []), direction.get("category", ""))

    raw_total = (
        major_fit * WEIGHTS["major"]
        + knowledge_score * WEIGHTS["knowledge"]
        + edu_score * WEIGHTS["education"]
        + interest_score * WEIGHTS["interest"]
        + (8.0 if is_target else 0.0)
    )
    total = round(min(100.0, raw_total), 1)

    reasons = []
    if is_target:
        reasons.append(f"🎯 你的期望岗位：已在个人画像中将「{direction['name']}」设为目标方向")
    if major_fit >= 85:
        reasons.append(f"专业高度对口：{major.get('name', '你的专业')} → {direction['name']}（适配度 {major_fit:.0f}%）")
    elif major_fit >= 65:
        reasons.append(f"专业较为对口：{major.get('name', '你的专业')} → {direction['name']}（适配度 {major_fit:.0f}%）")
    if knowledge_score >= 70:
        reasons.append(f"基础不错：已覆盖 {len(matched)}/{core_n} 项核心技能")
    elif knowledge_score >= 35:
        reasons.append(f"有部分基础：已覆盖 {len(matched)}/{core_n} 项核心技能，还有可补空间")
    else:
        reasons.append("该方向目前基础覆盖较少，适合作为探索方向")

    if edu_score >= 100:
        reasons.append(f"学历达标：最低要求 {direction.get('min_education', '大专')}，你是 {profile.get('education', '')}")
    elif edu_score >= 55:
        reasons.append(f"学历差一档：该方向常见最低要求为 {direction.get('min_education', '本科')}，建议边学边看是否有放宽岗位")
    else:
        reasons.append(f"学历差距较大：该方向常见最低要求为 {direction.get('min_education', '本科')}")

    if interest_score >= 100:
        reasons.append(f"兴趣匹配：你对「{direction.get('category', '')}」感兴趣")
    elif interest_score < 60:
        reasons.append("兴趣方向暂未覆盖此类岗位（若有兴趣可重新勾选）")

    return {
        **direction,
        "total_score": total,
        "is_target": is_target,
        "major_score": round(major_fit, 1),
        "knowledge_score": knowledge_score,
        "education_score": round(edu_score, 1),
        "interest_score": round(interest_score, 1),
        "matched_skills": matched,
        "missing_skills": missing,
        "matched_count": len(matched),
        "core_skill_count": core_n,
        "reasons": reasons,
    }


def match_level(total: float) -> str:
    if total >= 80:
        return "强烈推荐"
    if total >= 65:
        return "值得探索"
    if total >= 50:
        return "可以了解"
    return "匹配一般"


def recommend_directions(profile: dict) -> list[dict]:
    """给个人画像做全量方向评分，按总分从高到低排序。"""
    results = [score_direction(profile, d) for d in load_directions()]
    results.sort(key=lambda x: (-x["total_score"], x["name"]))
    for i, r in enumerate(results, 1):
        r["rank"] = i
    return results


def top_directions(profile: dict, n: int = 3) -> list[dict]:
    return recommend_directions(profile)[:n]


def roadmap_by_stage(direction_id: str) -> dict[int, list[dict]]:
    """返回某方向按阶段划分的课程（按原始顺序）。"""
    courses = courses_for_direction(direction_id)
    out: dict[int, list[dict]] = {1: [], 2: [], 3: [], 4: []}
    for c in courses:
        out.setdefault(int(c.get("stage", 2)), []).append(c)
    return out


def next_courses(profile: dict, direction_id: str, limit: int = 5) -> list[dict]:
    """推荐下一步可学的课：先修已满足 → 覆盖技能缺口更多 → 阶段更早 → 学时更短。"""
    learned = set(profile.get("learned_courses", []))
    direction = direction_by_id(direction_id) or {}
    missing = set(direction.get("core_skills", [])) - get_covered_skills(profile)
    candidates = []
    for c in courses_for_direction(direction_id):
        if c["id"] in learned:
            continue
        prereq = c.get("prereq", [])
        ready = all(p in learned for p in prereq)
        gap_hit = len(set(c.get("skills", [])) & missing)
        candidates.append((0 if ready else 1, -gap_hit, c.get("stage", 9), c.get("hours", 99), c["id"], c))
    candidates.sort(key=lambda x: x[:5])
    return [x[-1] for x in candidates[:limit]]


def build_learning_plan(profile: dict, direction_id: str) -> dict:
    """按每周可投入时间给未学课程排一个周计划。

    排序：先修课必须先于后续课（拓扑）；满足先修后，同阶段优先覆盖更多缺口技能，再按学时。
    """
    learned = set(profile.get("learned_courses", []))
    weekly = max(1, int(profile.get("weekly_hours", 10) or 10))
    all_pending = [c for c in courses_for_direction(direction_id) if c["id"] not in learned]
    # 先修课可能属于另一个方向（如 LoRA→PyTorch）；把未学的外部先修也纳入计划。
    _have_ids = {c["id"] for c in all_pending}
    _i = 0
    while _i < len(all_pending):
        for _p in all_pending[_i].get("prereq", []):
            if _p not in learned and _p not in _have_ids:
                _pc = course_by_id(_p)
                if _pc:
                    all_pending.append(_pc)
                    _have_ids.add(_p)
        _i += 1
    direction = direction_by_id(direction_id) or {}
    missing = set(direction.get("core_skills", [])) - get_covered_skills(profile)
    remaining = {c["id"] for c in all_pending}
    scheduled = set(learned)
    pending = []
    while remaining:
        ready = [c for c in all_pending if c["id"] in remaining and all(p in scheduled for p in c.get("prereq", []))]
        if not ready:  # 数据里可能有环或指向缺失先修：兜底仍按当前可选项排
            ready = [c for c in all_pending if c["id"] in remaining]
        ready.sort(key=lambda c: (c.get("stage", 9), -len(set(c.get("skills", [])) & missing), c.get("hours", 99), c["id"]))
        pick = ready[0]
        pending.append(pick)
        remaining.remove(pick["id"])
        scheduled.add(pick["id"])
    week = 1
    rows = []
    for c in pending:
        weeks = max(1, math.ceil(c.get("hours", 1) / weekly))
        rows.append({
            "week_start": week,
            "week_end": week + weeks - 1,
            "week_range": f"第 {week}–{week + weeks - 1} 周",
            "course_id": c["id"],
            "course": c["name"],
            "stage": c.get("stage", 2),
            "stage_name": STAGE_META.get(c.get("stage", 2), {}).get("name", "学习"),
            "hours": c.get("hours", 0),
            "weeks": weeks,
            "gap_hit": len(set(c.get("skills", [])) & missing),
        })
        week += weeks
    total_hours = sum(c.get("hours", 0) for c in pending)
    return {"rows": rows, "total_hours": total_hours, "estimated_weeks": week - 1, "weekly_hours": weekly,
            "pending_count": len(pending), "order_rule": "先修拓扑 → 同阶段技能缺口覆盖 → 学时"}


def profile_completeness(profile: dict) -> int:
    """粗略的画像完整度。"""
    checks = [bool(profile.get("education")), bool(profile.get("major_id")),
              bool(profile.get("learned_courses")), bool(profile.get("skills")), bool(profile.get("interests"))]
    return int(sum(checks) / len(checks) * 100)


def summary_line(profile: dict) -> str:
    m = major_by_id(profile.get("major_id", "")) or {}
    targets = [direction_by_id(did)["name"] for did in (profile.get("target_directions") or []) if direction_by_id(did)]
    target_part = f" · 期望岗位：{' / '.join(targets[:2])}" if targets else ""
    return f'{profile.get("education", "未填学历")} · {m.get("name", "未选专业")}{target_part} · 已学 {len(profile.get("learned_courses", []))} 门课 · {len(profile.get("skills", []))} 项技能'
