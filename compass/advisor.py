# -*- coding: utf-8 -*-
"""Career Compass AI 学习顾问：基于当前画像的本地问答 + 可选智谱 GLM 增强。"""
from __future__ import annotations

import copy
import re

from .data import all_interest_options, all_skill_names, course_by_id, load_courses, load_directions, load_major_options
from .database import get_glm_api_key, get_glm_base_url, get_glm_model
from .engine import build_learning_plan, match_level, next_courses, recommend_directions, summary_line

SUGGESTED_QUESTIONS = [
    "我该先学什么？",
    "这周怎么安排？",
    "还缺哪些技能？",
    "这个方向前景怎么样？",
    "后端开发和大模型应用开发哪个更适合我？",
]

MAX_CONTEXT_TURNS = 10  # 最多携带最近 10 轮对话（20 条 user/assistant 消息）


def _skill_in_text(skill: str, text_lower: str) -> bool:
    """技能匹配：含英文字母/数字的技能要求非 ASCII 词边界，避免 JavaScript 误命中 Java、Django 误命中 Go。"""
    s = skill.lower()
    if not s:
        return False
    if re.search(r"[a-z0-9]", s):
        prefix = r"(?<![a-z0-9_])" if re.match(r"[a-z0-9]", s[0]) else ""
        suffix = r"(?![a-z0-9_])" if re.match(r"[a-z0-9]", s[-1]) else ""
        return bool(re.search(prefix + re.escape(s) + suffix, text_lower))
    return s in text_lower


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

    # 自评技能：只在含技能触发词的分句内提取，避免把专业名/目标方向名误计为已掌握技能
    _skill_clauses = [
        cl for cl in re.split(r"[，,。；;！？!?\n]+", t)
        if any(k in cl for k in ("我会", "我会用", "我学过", "我掌握", "我懂", "我擅长", "熟悉", "会用"))
        or re.match(r"^\s*会\s*[A-Za-z0-9\u4e00-\u9fff]", cl)
    ]
    _skill_clauses = [cl for cl in _skill_clauses if "不会" not in cl]
    if _skill_clauses:
        _skill_text_low = " ".join(_skill_clauses).lower()
        for s in all_skill_names():
            if len(s) >= 2 and _skill_in_text(s, _skill_text_low) and s not in p.get("skills", []):
                p.setdefault("skills", []).append(s)
                changes.append(f"技能 +{s}")

    # 学历
    if any(k in t for k in ("我是", "我读", "我的学历")):
        for edu in ("大专", "本科", "硕士", "博士"):
            if edu in t and p.get("education") != edu:
                p["education"] = edu
                changes.append(f"学历 → {edu}")
                break

    # 专业（覆盖本科 845 + 硕士 181，按最长名称优先匹配）
    if any(k in t for k in ("我专业", "我的专业", "我读的是", "我学的是", "我是", "专业是")):
        for m in sorted(load_major_options(), key=lambda x: len(x["name"]), reverse=True):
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


def _find_course(text: str):
    """从问题里找课程名（忽略空格）；最长匹配优先。"""
    t = text.replace(" ", "").lower()
    hit = None
    for c in load_courses():
        nm = c["name"].replace(" ", "").lower()
        if nm and nm in t and (hit is None or len(nm) > hit[0]):
            hit = (len(nm), c)
    return hit[1] if hit else None


def _course_detail_answer(c: dict) -> str:
    """AI 学习问答的本地课程详解：优先学习包的 core 知识点，否则用一句简介。"""
    lines = [f"**《{c['name']}》** · {c.get('hours', 0)} 学时 · {c.get('level', '')}"]
    brief = c.get("brief") or c.get("summary", "")
    if brief:
        lines.append(brief)
    pack = c.get("learning_pack") or {}
    if pack.get("objective"):
        lines.append("\n🎯 **学完能做什么**：" + pack["objective"])
    if pack.get("key_content"):
        lines.append("\n📌 **核心知识点**：")
        for i, k in enumerate(pack["key_content"], 1):
            lines.append(f"{i}. **{k.get('topic', '')}**：{k.get('content', '')}")
    if pack.get("outline"):
        lines.append("\n🗺️ **章节顺序**：" + " → ".join(x.get("title", "") for x in pack["outline"]))
    if pack.get("practice"):
        lines.append("\n🛠️ **动手任务**：" + pack["practice"])
    if pack.get("search_keywords"):
        lines.append("\n🔎 **自己去搜**：" + " / ".join(pack["search_keywords"]))
    if not pack:
        lines.append("\n目前这门课有一句简介；想看更多，可以先从「学习路线」看同方向的核心课。")
    return "\n".join(lines)


def _recent_history(history: list[dict] | None, max_turns: int = MAX_CONTEXT_TURNS) -> list[dict]:
    """提取最近 max_turns 轮（最多 2 * max_turns 条）有效对话历史，跳过开场白。"""
    if not history:
        return []
    cleaned = [
        {"role": m["role"], "content": str(m.get("content", "")).strip()}
        for m in history
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and str(m.get("content", "")).strip()
    ]
    # 跳过开头未对应用户提问的欢迎语
    while cleaned and cleaned[0]["role"] == "assistant":
        cleaned.pop(0)
    limit = max(0, int(max_turns)) * 2
    return cleaned[-limit:] if limit else []


def _resolve_focus_direction(question: str, recs: list[dict], history: list[dict] | None) -> dict:
    """结合当前问题与最近 10 轮上下文，判断当前讨论的目标方向。"""
    by_id = {r["id"]: r for r in recs}
    dir_ids = _find_direction_ids(question)
    if len(dir_ids) == 1 and dir_ids[0] in by_id:
        return by_id[dir_ids[0]]

    # 追问场景：从最近历史对话中倒序查找用户/助手明确讨论过的单一方向
    recent = _recent_history(history)
    if recent:
        for msg in reversed(recent):
            if msg["role"] != "user":
                continue
            prev_ids = _find_direction_ids(msg["content"])
            if len(prev_ids) == 1 and prev_ids[0] in by_id:
                return by_id[prev_ids[0]]
    return recs[0]


def _base_answer(profile: dict, target: dict | None = None) -> str:
    recs = recommend_directions(profile)
    top = target or recs[0]
    if top["id"] == recs[0]["id"]:
        return f"按你现在的画像（{summary_line(profile)}），第一推荐是 **{top['icon']} {top['name']}**（综合匹配度 {top['total_score']:.1f}%，{match_level(top['total_score'])}）。"
    return f"结合你刚才关注的 **{top['icon']} {top['name']}**（当前画像综合匹配度 {top['total_score']:.1f}%，{match_level(top['total_score'])}）："


def answer_question(
    question: str,
    profile: dict,
    use_llm: bool = True,
    history: list[dict] | None = None,
    feedback_hint: str | None = None,
    memory_text: str | None = None,
) -> dict:
    """回答学习顾问问题（支持最近 10 轮上下文），返回 {answer, profile, changes}。"""
    q = question.strip()
    newp, changes = _apply_profile_updates(q, profile)
    recs = recommend_directions(newp)
    recent = _recent_history(history)
    focus = _resolve_focus_direction(q, recs, recent)
    answer = ""

    dir_ids = _find_direction_ids(q)
    _course = _find_course(q)

    if _course is not None and any(k in q for k in ("课", "详细", "介绍", "讲什么", "知识点", "怎么学")):
        answer = _course_detail_answer(_course)
    elif len(dir_ids) >= 2 and any(k in q for k in ("哪个", "对比", "比较", "还是")):
        by_id = {r["id"]: r for r in recs}
        lines = ["我们对比一下这几个方向："]
        for did in dir_ids[:3]:
            r = by_id.get(did)
            if not r:
                continue
            lines.append(f"- **{r['icon']} {r['name']}**：综合 {r['total_score']:.1f}%（{match_level(r['total_score'])}）｜专业匹配 {r['major_score']:.0f}｜已有基础 {r['knowledge_score']:.0f}｜学历 {r['education_score']:.0f}｜兴趣 {r['interest_score']:.0f}")
            lines.append(f"  缺口：{'、'.join(r['missing_skills']) or '无'}；典型岗位：{' / '.join(r['entry_roles'])}")
        best = max((by_id[d] for d in dir_ids if d in by_id), key=lambda x: x["total_score"])
        lines.append(f"按你当前画像，**{best['name']}** 更匹配，建议优先考虑。")
        answer = "\n".join(lines)
    elif any(k in q for k in ("先学", "从哪", "第一门", "怎么开始", "学什么", "学哪", "课程")):
        nxt = next_courses(newp, focus["id"], 5)
        ans_lines = [_base_answer(newp, focus), "建议从这些课开始："]
        for i, c in enumerate(nxt, 1):
            ans_lines.append(f"{i}. 《{c['name']}》— {c['hours']} 学时 · {c['level']} · {c['summary']}")
        ans_lines.append("先学第一门，完成后在「学习打卡」里打勾；画像的「已有基础」会同步更新。")
        answer = "\n".join(ans_lines)
    elif any(k in q for k in ("这周", "周计划", "安排", "时间")):
        plan = build_learning_plan(newp, focus["id"])
        rows = plan["rows"][:3]
        if not rows:
            answer = f"目标方向「{focus['name']}」的课程你都已经标记为已学，可以直接进入项目实战或求职冲刺。"
        else:
            ans_lines = [f"按每周 {plan['weekly_hours']} 小时、目标方向「{focus['name']}」来排："]
            for r in rows:
                ans_lines.append(f"- {r['week_range']}：《{r['course']}》{r['hours']} 学时 · {r['stage_name']}")
            ans_lines.append(f"按这个节奏，待学 {plan['pending_count']} 门 / {plan['total_hours']} 学时，约 {plan['estimated_weeks']} 周完成。完整计划看「学习规划」页。")
            answer = "\n".join(ans_lines)
    elif any(k in q for k in ("还缺", "缺口", "缺什么", "差什么", "短板")):
        answer = f"针对 **{focus['name']}**，你的核心技能缺口是：{'、'.join(focus['missing_skills']) or '没有明显缺口'}。\n已具备：{'、'.join(focus['matched_skills']) or '暂无'}。"
    elif any(k in q for k in ("薪资", "工资", "待遇", "收入")):
        answer = "Career Compass 不提供薪资数据：薪资受地区、公司、岗位级别和行业影响很大，也没有统一的权威口径。建议查看目标城市/公司的最新招聘 JD 或官方薪酬报告。"
    elif "前景" in q:
        answer = f"**{focus['icon']} {focus['name']}**：{focus['outlook']}。典型岗位：{' / '.join(focus['entry_roles'])}。"
    elif any(k in q for k in ("适合", "能不能", "匹配", "推荐什么", "推荐哪个")):
        lines = ["按你当前画像，排名前 5 的方向是："]
        for r in recs[:5]:
            lines.append(f"{r['rank']}. {r['icon']} {r['name']} — {r['total_score']:.1f}% · {match_level(r['total_score'])}")
        lines.append("如果你说的不是这些，可以告诉我你的兴趣、学历或学过的课程，我再帮你更新画像。")
        answer = "\n".join(lines)
    elif any(k in q for k in ("你好", "你是谁", "能做什么", "帮助")):
        answer = "我是 Career Compass 的 AI 学习问答助手。你可以问我：先学什么、这周怎么安排、还缺哪些技能、两个方向怎么选。也可以说“我学过 Python”“我是本科”“我学完了《Python程序设计》”，我会帮你更新画像。"
    else:
        answer = _base_answer(newp, focus) + "\n你可以问我：先学什么、这周怎么安排、还缺哪些技能、哪个方向更适合我。"

    if changes:
        answer = "✏️ 已更新你的画像：" + "；".join(changes) + "\n\n" + answer

    llm_error = None
    # 可选：配置了 GLM API Key 时，把长期记忆与反馈改进提示一起传入大模型润色回答。
    if use_llm and get_glm_api_key():
        try:
            enhanced = _glm_answer(
                q,
                newp,
                answer,
                history=recent,
                memory_text=memory_text,
                feedback_hint=feedback_hint,
            )
            if enhanced:
                answer = enhanced
        except Exception as e:
            llm_error = str(e)[:200]

    if memory_text:
        answer = answer.rstrip() + f"\n\n🧠 长期记忆：已参考你的偏好——{memory_text}"
    if feedback_hint:
        answer = answer.rstrip() + f"\n\n🛠 已按此前反馈改进：{feedback_hint}"

    return {"answer": answer, "profile": newp, "changes": changes, "llm_error": llm_error}


def _build_llm_messages(
    question: str,
    profile: dict,
    local_answer: str,
    history: list[dict] | None = None,
    memory_text: str | None = None,
    feedback_hint: str | None = None,
) -> list[dict]:
    """构建带最近 10 轮对话上下文的 LLM messages 列表。"""
    recs = recommend_directions(profile)[:5]
    top5_str = "; ".join(f"{r['name']}{r['total_score']}%" for r in recs)
    extra_blocks = []
    if memory_text:
        extra_blocks.append(f"用户长期学习偏好（请务必遵守）：{memory_text}")
    if feedback_hint:
        extra_blocks.append(f"历史负反馈改进要求（请避免再犯）：{feedback_hint}")
    extra_str = ("\n" + "\n".join(extra_blocks)) if extra_blocks else ""
    system_prompt = (
        "你是 Career Compass 的 AI 学习问答助手，回答要具体、简洁、中文，并充分衔接多轮对话上下文。\n"
        f"当前用户画像：{summary_line(profile)}\n"
        f"当前 Top5 推荐方向：{top5_str}{extra_str}\n"
        f"本轮本地知识库参考信息：\n{local_answer}"
    )
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(_recent_history(history, max_turns=MAX_CONTEXT_TURNS))
    messages.append({"role": "user", "content": question})
    return messages


def _glm_answer(
    question: str,
    profile: dict,
    local_answer: str,
    history: list[dict] | None = None,
    memory_text: str | None = None,
    feedback_hint: str | None = None,
) -> str | None:
    """可选智谱 GLM 增强（携带最近 10 轮对话上下文）；没配置 key 时永远不用。"""
    import requests

    messages = _build_llm_messages(
        question, profile, local_answer, history=history, memory_text=memory_text, feedback_hint=feedback_hint
    )
    r = requests.post(
        _glm_endpoint(),
        headers={"Authorization": "Bearer " + str(get_glm_api_key())},
        json={
            "model": get_glm_model(),
            "messages": messages,
            "temperature": 0.5,
            "max_tokens": 800,
        },
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


def _glm_endpoint() -> str:
    base = get_glm_base_url()
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def stream_glm_answer(
    question: str,
    profile: dict,
    local_answer: str,
    history: list[dict] | None = None,
    memory_text: str | None = None,
    feedback_hint: str | None = None,
):
    """逐字流式返回 GLM 回答（OpenAI 兼容 SSE）；调用失败时让调用方回退本地回答。"""
    import json

    import requests

    messages = _build_llm_messages(
        question, profile, local_answer, history=history, memory_text=memory_text, feedback_hint=feedback_hint
    )
    with requests.post(
        _glm_endpoint(),
        headers={"Authorization": "Bearer " + str(get_glm_api_key())},
        json={
            "model": get_glm_model(),
            "messages": messages,
            "temperature": 0.5,
            "max_tokens": 800,
            "stream": True,
        },
        timeout=(6, 35),
        stream=True,
    ) as r:
        r.raise_for_status()
        got_any = False
        for raw in r.iter_lines(decode_unicode=True):
            if not raw:
                continue
            line = raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else raw
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            try:
                data = json.loads(payload)
            except Exception:
                continue
            choices = data.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            piece = delta.get("content") or ""
            if piece:
                got_any = True
                yield piece
        if not got_any:
            raise RuntimeError("GLM 返回了空回答")
