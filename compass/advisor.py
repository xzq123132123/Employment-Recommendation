# -*- coding: utf-8 -*-
"""Career Compass AI 学习顾问：基于当前画像的本地问答 + 可选 DeepSeek 增强。"""
from __future__ import annotations

import copy
import os
import re

from .data import all_interest_options, all_skill_names, course_by_id, load_courses, load_directions, load_major_catalog
from .database import get_deepseek_api_key
from .engine import build_learning_plan, match_level, next_courses, recommend_directions, summary_line

SUGGESTED_QUESTIONS = [
    "我该先学什么？",
    "这周怎么安排？",
    "还缺哪些技能？",
    "这个方向前景怎么样？",
    "后端开发和大模型应用开发哪个更适合我？",
]


def _apply_profile_updates(text: str, profile: dict) -> tuple[dict, list[str]]:
    """从一句自然语言里识别“我学过 X / 我是本科 / 我想做 AI”等，并更新画像。"""
    p = copy.deepcopy(profile)
    changes: list[str] = []
    t = text.strip()
    low = t.lower()

    # 学完某门课程 -> learned_courses
    if any(k in t for k in ("学完", "学过了", "已完成", "我学了", "打卡")):
        for c in load_courses():
            if c["name"].lower() in low and c["id"] not in p.get("learned_courses", []):
                p.setdefault("learned_courses", []).append(c["id"])
                changes.append(f"已学 +《{c['name']}》")
        if not changes:
            # 「学完了」后面只有课程简称时，按包含关系再做一次宽松匹配
            for c in load_courses():
                short = c["name"].replace(" ", "")
                if len(short) >= 4 and short in t.replace(" ", "") and c["id"] not in p.get("learned_courses", []):
                    p.setdefault("learned_courses", []).append(c["id"])
                    changes.append(f"已学 +《{c['name']}》")

    # 自评技能
    if any(k in t for k in ("我会", "我会用", "我学过", "我掌握", "我懂", "我擅长")):
        for s in all_skill_names():
            if len(s) >= 2 and s.lower() in low and s not in p.get("skills", []):
                p.setdefault("skills", []).append(s)
                changes.append(f"技能 +{s}")

    # 学历
    if any(k in t for k in ("我是", "我读", "我的学历")):
        for edu in ("大专", "本科", "硕士", "博士"):
            if edu in t and p.get("education") != edu:
                p["education"] = edu
                changes.append(f"学历 → {edu}")
                break

    # 专业
    if any(k in t for k in ("我专业", "我的专业", "我读的是", "我学的是")):
        for m in load_major_catalog():
            if m["name"] in t and p.get("major_id") != m["id"]:
                p["major_id"] = m["id"]
                changes.append(f"专业 → {m['name']}")
                break

    # 兴趣类别
    if any(k in t for k in ("我想做", "我感兴趣", "我想去", "我喜欢")):
        for cat in all_interest_options():
            if cat in t and cat not in p.get("interests", []):
                p.setdefault("interests", []).append(cat)
                changes.append(f"兴趣 +{cat}")

    # 每周投入时间
    m = re.search(r"每周.{0,4}?(\d+)\s*小时", t)
    if m:
        v = max(1, min(40, int(m.group(1))))
        if p.get("weekly_hours") != v:
            p["weekly_hours"] = v
            changes.append(f"每周投入 → {v} 小时")

    return p, changes


def _find_direction_ids(text: str) -> list[str]:
    t = text.replace(" ", "")
    found = []
    for d in load_directions():
        nm = d["name"].replace(" ", "")
        if nm in t or d["id"] in t.lower():
            found.append(d["id"])
    # 常见简称
    for alias, did in {"大模型": "llm_app", "前后端": "backend", "算法": "algorithm_eng", "产品": "product_manager"}.items():
        if alias in text and did not in found:
            found.append(did)
    return found


def _base_answer(profile: dict) -> str:
    recs = recommend_directions(profile)
    top = recs[0]
    return f"按你现在的画像（{summary_line(profile)}），第一推荐是 **{top['icon']} {top['name']}**（综合匹配度 {top['total_score']:.1f}%，{match_level(top['total_score'])}）。"


def answer_question(question: str, profile: dict, use_llm: bool = True) -> dict:
    """回答学习顾问问题，返回 {answer, profile, changes}。"""
    q = question.strip()
    newp, changes = _apply_profile_updates(q, profile)
    recs = recommend_directions(newp)
    top = recs[0]
    qlow = q.lower()
    answer = ""

    dir_ids = _find_direction_ids(q)

    if len(dir_ids) >= 2 and any(k in q for k in ("哪个", "对比", "比较", "还是")):
        by_id = {r["id"]: r for r in recs}
        lines = ["我们对比一下这几个方向："]
        for did in dir_ids[:3]:
            r = by_id.get(did)
            if not r:
                continue
            lines.append(f"- **{r['icon']} {r['name']}**：综合 {r['total_score']:.1f}%（{match_level(r['total_score'])}）｜专业匹配 {r['major_score']:.0f}｜已有基础 {r['knowledge_score']:.0f}｜学历 {r['education_score']:.0f}｜兴趣 {r['interest_score']:.0f}｜参考月薪 {r['salary_range']}")
            lines.append(f"  缺口：{'、'.join(r['missing_skills']) or '无'}；典型岗位：{' / '.join(r['entry_roles'])}")
        best = max((by_id[d] for d in dir_ids if d in by_id), key=lambda x: x["total_score"])
        lines.append(f"按你当前画像，**{best['name']}** 更匹配，建议优先考虑。")
        answer = "\n".join(lines)
    elif any(k in q for k in ("先学", "从哪", "第一门", "怎么开始", "学什么", "学哪", "课程")):
        nxt = next_courses(newp, top["id"], 5)
        ans_lines = [_base_answer(newp), "建议从这些课开始："]
        for i, c in enumerate(nxt, 1):
            ans_lines.append(f"{i}. 《{c['name']}》— {c['hours']} 学时 · {c['level']} · {c['summary']}")
        ans_lines.append("先学第一门，完成后在「学习打卡」里打勾；画像的「已有基础」会同步更新。")
        answer = "\n".join(ans_lines)
    elif any(k in q for k in ("这周", "周计划", "安排", "时间")):
        plan = build_learning_plan(newp, top["id"])
        rows = plan["rows"][:3]
        ans_lines = [f"按每周 {plan['weekly_hours']} 小时、你的第1推荐「{top['name']}」来排："]
        for r in rows:
            ans_lines.append(f"- {r['week_range']}：《{r['course']}》{r['hours']} 学时 · {r['stage_name']}")
        ans_lines.append(f"按这个节奏，待学 {plan['pending_count']} 门 / {plan['total_hours']} 学时，约 {plan['estimated_weeks']} 周完成。完整计划看「学习计划」页。")
        answer = "\n".join(ans_lines)
    elif any(k in q for k in ("还缺", "缺口", "缺什么", "差什么", "短板")):
        answer = f"你第一推荐 **{top['name']}** 的核心技能缺口是：{'、'.join(top['missing_skills']) or '没有明显缺口'}。\n已具备：{'、'.join(top['matched_skills']) or '暂无'}。"
    elif any(k in q for k in ("前景", "薪资", "工资", "待遇", "收入")):
        answer = f"**{top['icon']} {top['name']}**：{top['outlook']}。\n参考月薪：{top['salary_range']}。典型岗位：{' / '.join(top['entry_roles'])}。\n（薪资为整理参考，不是实时数据）"
    elif any(k in q for k in ("适合", "能不能", "匹配", "推荐什么", "推荐哪个")):
        lines = [f"按你当前画像，排名前 5 的方向是："]
        for r in recs[:5]:
            lines.append(f"{r['rank']}. {r['icon']} {r['name']} — {r['total_score']:.1f}% · {match_level(r['total_score'])}")
        lines.append("如果你说的不是这些，可以告诉我你的兴趣、学历或学过的课程，我再帮你更新画像。")
        answer = "\n".join(lines)
    elif any(k in q for k in ("你好", "你是谁", "能做什么", "帮助")):
        answer = "我是 Career Compass 的 AI 学习顾问。你可以问我：先学什么、这周怎么安排、还缺哪些技能、两个方向怎么选。也可以说“我学过 Python”“我是本科”“我学完了《Python程序设计》”，我会帮你更新画像。"
    else:
        answer = _base_answer(newp) + "\n你可以问我：先学什么、这周怎么安排、还缺哪些技能、哪个方向更适合我。"

    if changes:
        answer = "✏️ 已更新你的画像：" + "；".join(changes) + "\n\n" + answer

    # 可选：配置了 DEEPSEEK_API_KEY 时，用大模型润色回答。
    if use_llm and get_deepseek_api_key():
        try:
            enhanced = _deepseek_answer(q, newp, answer)
            if enhanced:
                answer = enhanced
        except Exception:
            pass

    return {"answer": answer, "profile": newp, "changes": changes}


def _deepseek_answer(question: str, profile: dict, local_answer: str) -> str | None:
    """可选 DeepSeek 增强；没配置 key 时永远不用。"""
    import requests

    recs = recommend_directions(profile)[:5]
    context = f"画像：{summary_line(profile)}\nTop5：{'; '.join(f'{r['name']}{r['total_score']}%' for r in recs)}\n本地参考回答：{local_answer}"
    prompt = f"你是 Career Compass 的 AI 学习顾问，回答要具体、简洁、中文。\n{context}\n用户问：{question}"
    r = requests.post(
        "https://api.deepseek.com/chat/completions",
        headers={"Authorization": "Bearer " + str(get_deepseek_api_key())},
        json={"model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
              "messages": [{"role": "user", "content": prompt}], "temperature": 0.5, "max_tokens": 800},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()
