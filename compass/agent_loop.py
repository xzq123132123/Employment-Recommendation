# -*- coding: utf-8 -*-
"""目标学习 Agent 的决策循环、工具注册表、目标理解与效果评估。

这是对 `goal_agent` 的延伸：`goal_agent` 提供确定性的规则函数，
这里把它们组织成可审计的 `plan -> act -> observe` 步骤，并支持逐轮记录。
GLM Key 存在时可让 LLM 选择下一步工具；没有 Key 或调用失败时使用规则策略，保证可用。
"""
from __future__ import annotations

import json
import math
import re
import uuid
from datetime import date, datetime

from .database import get_glm_api_key, get_glm_base_url, get_glm_model
from .engine import next_courses, recommend_directions, summary_line
from .goal_agent import build_goal_plan, review_goal


AGENT_MAX_STEPS = 10

TOOL_SPECS: dict[str, dict] = {
    "get_profile": {
        "description": "读取当前用户的个人画像：学历、专业、已学课程、技能、兴趣、每周可投入时间。",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    "recommend_directions": {
        "description": "按画像计算 300 个就业方向的四维匹配度排行，返回 Top 3 与目标方向分数。",
        "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "default": 3}}, "required": []},
    },
    "search_courses": {
        "description": "按方向与技能缺口搜索下一批候选课程（按阶段/学时）。",
        "parameters": {"type": "object", "properties": {"direction_id": {"type": "string"}, "limit": {"type": "integer", "default": 3}}, "required": ["direction_id"]},
    },
    "build_learning_plan": {
        "description": "调用学习计划引擎，按目标方向、目标周数和每周小时数生成分阶段周计划与可行性诊断。",
        "parameters": {"type": "object", "properties": {"direction_id": {"type": "string"}, "target_weeks": {"type": "integer"}, "weekly_hours": {"type": "integer"}, "goal_text": {"type": "string"}}, "required": ["direction_id", "target_weeks", "weekly_hours"]},
    },
    "evaluate_goal": {
        "description": "评估刚生成的目标计划：是否可行、所需每周小时、最少需要周数、技能缺口。",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}

POLICY = [
    ("get_profile", "① 先读取画像：学历、专业、已学课程、每周可投入时间。"),
    ("recommend_directions", "② 对 300 个方向做四维匹配度排序，确认目标方向与技能缺口。"),
    ("search_courses", "③ 按方向和技能缺口检索优先课程，确认下一步学什么。"),
    ("build_learning_plan", "④ 调用学习计划引擎，按目标周期与每周小时数排周计划。"),
    ("evaluate_goal", "⑤ 检查计划可行性，给出所需每周小时与调整建议。"),
]
POLICY_NAMES = [x[0] for x in POLICY]


class ToolRegistry:
    """给规划循环用的最小工具层：只有一个出口 `call(name, args)`，并记录调用。"""

    def __init__(self, profile: dict):
        self.profile = profile
        self.draft = None
        self.call_count = 0

    def call(self, name: str, arguments: dict | None = None) -> dict:
        args = dict(arguments or {})
        self.call_count += 1
        if name == "get_profile":
            return {
                "education": self.profile.get("education", ""),
                "major_id": self.profile.get("major_id", ""),
                "learned_courses_count": len(self.profile.get("learned_courses", [])),
                "skills_count": len(self.profile.get("skills", [])),
                "weekly_hours": self.profile.get("weekly_hours", 10),
                "target_weeks": self.profile.get("target_weeks", 12),
                "summary": summary_line(self.profile),
            }
        if name == "recommend_directions":
            limit = int(args.get("limit", 3) or 3)
            recs = recommend_directions(self.profile)
            return {
                "total": len(recs),
                "top3": [{"id": r["id"], "name": r["name"], "score": round(float(r["total_score"]), 1)} for r in recs[:limit]],
                "top_direction_id": recs[0]["id"] if recs else None,
            }
        if name == "search_courses":
            did = args.get("direction_id") or ""
            limit = int(args.get("limit", 3) or 3)
            cs = next_courses(self.profile, did, limit)
            return {"count": len(cs), "courses": [{"id": c["id"], "name": c["name"], "stage": c.get("stage"), "hours": c.get("hours")} for c in cs]}
        if name == "build_learning_plan":
            did = args.get("direction_id") or ""
            weeks = int(args.get("target_weeks", self.profile.get("target_weeks", 12)))
            hours = int(args.get("weekly_hours", self.profile.get("weekly_hours", 10)))
            self.draft = build_goal_plan(self.profile, did, weeks, hours, args.get("goal_text", ""))
            d = self.draft
            return {"direction": d["direction_name"], "total_hours": d["total_hours"], "estimated_weeks": d["estimated_weeks"],
                    "pending_count": len(d["plan_rows"]), "feasible": d["feasible"], "verdict": d["verdict"]}
        if name == "evaluate_goal":
            if not self.draft:
                return {"error": "还没有生成计划，无法评估"}
            d = self.draft
            return {"feasible": d["feasible"], "required_weekly": d.get("required_weekly"),
                    "min_feasible_weeks": d.get("min_feasible_weeks"), "match_score": d.get("match_score"),
                    "missing_skills": len(d.get("missing_skills", [])), "verdict": d["verdict"]}
        raise ValueError(f"未知工具：{name}")

    def specs(self) -> list[dict]:
        return [{"name": k, **v} for k, v in TOOL_SPECS.items()]


# ---------- 自然语言目标解析 ----------

_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _num(s: str) -> float | None:
    try:
        return float(s)
    except Exception:
        if s in _CN_DIGITS:
            return float(_CN_DIGITS[s])
        return None


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", (s or "").lower())


def _match_direction(text: str, recs: list[dict]) -> dict | None:
    """按方向名/名字片段匹配；最长匹配优先，同级按推荐分高优先。"""
    n = _norm(text)
    best = None
    for i, r in enumerate(recs):
        nm = _norm(r["name"])
        if nm and nm in n:
            key = (1, len(nm), -i)
            if best is None or key > best[0]:
                best = (key, r)
        for token in re.split(r"[/（）()·、\-\s]+", r["name"]):
            t = _norm(token)
            if len(t) >= 2 and t in n:
                key = (0, len(t), -i)
                if best is None or key > best[0]:
                    best = (key, r)
    if best:
        return best[1]
    aliases = {"后端": "backend", "前端": "frontend", "算法": "algorithm_eng", "大模型": "llm_app", "数据分析": "data_analysis",
               "数据科学": "data_scientist", "网络安全": "cybersecurity", "运维": "devops", "测试": "test_dev", "会计": "accounting",
               "人力": "hr", "教师": "teaching", "老师": "teaching", "医生": "clinical_medicine", "护士": "nursing", "律师": "litigation",
               "公务员": "public_admin", "新媒体": "new_media", "机械": "mech_design", "土木": "civil_engineering", "建筑": "architecture",
               "芯片": "chip_design", "自动驾驶": "autonomous_driving", "新能源": "new_energy"}
    for a, did in aliases.items():
        if a in n:
            for r in recs:
                if r["id"] == did:
                    return r
    return None


def parse_goal_text(goal_text: str, profile: dict) -> dict:
    """从一句中文目标中解析：方向、目标周数、每周可投入时间。

    例：「我想 8 周后能投后端岗，每周 15 小时」→ backend / 8 / 15
    识别不到的字段用画像默认值，并明确写在 assumptions 里，不假装是用户说的。
    """
    text = (goal_text or "").strip()
    n = _norm(text)
    recs = recommend_directions(profile)
    assumptions: list[str] = []

    rec = _match_direction(text, recs) if text else None
    direction_auto = rec is not None
    if rec is None:
        rec = recs[0]
        assumptions.append(f"没有识别到明确的方向，按画像推荐 Top1「{rec['name']}」；不是你的原话，可在表单手动改。")

    target_weeks = None
    m = re.search(r"(\d+(?:\.\d+)?|[一二两三四五六七八九十])\s*(?:周|星期|个星期)", n)
    if m:
        v = _num(m.group(1)); target_weeks = int(math.ceil(v)) if v else None
    if target_weeks is None:
        m = re.search(r"(\d+(?:\.\d+)?|[一二两三四五六七八九十])\s*(?:个月|月)", n)
        if m:
            v = _num(m.group(1)); target_weeks = int(math.ceil(v * 30 / 7)) if v else None
    if target_weeks is None and "半年" in n:
        target_weeks = 26
    if target_weeks is None:
        m = re.search(r"(\d+(?:\.\d+)?|[一二两三四五六七八九十])\s*年", n)
        if m:
            v = _num(m.group(1)); target_weeks = int(math.ceil((v or 0) * 52)) if v else None
    if target_weeks is None:
        m = re.search(r"(\d+(?:\.\d+)?|[一二两三四五六七八九十])\s*天", n)
        if m:
            v = _num(m.group(1)); target_weeks = int(math.ceil((v or 0) / 7)) if v else None
    if target_weeks is None:
        target_weeks = int(profile.get("target_weeks", 12))
        assumptions.append(f"没有识别到期限，默认用你的画像目标 {target_weeks} 周。")
    target_weeks = max(1, int(target_weeks))

    weekly = None
    m = re.search(r"每天[^0-9]{0,4}(\d+(?:\.\d+)?|[一二两三四五六七八九十])\s*(?:个)?(?:小时|h)", n)
    if m:
        v = _num(m.group(1)); weekly = int(round((v or 0) * 7))
    if weekly is None:
        m = re.search(r"每周[^0-9]{0,4}(\d+(?:\.\d+)?|[一二两三四五六七八九十])\s*(?:个)?(?:小时|h)", n)
        if m:
            v = _num(m.group(1)); weekly = int(round(v)) if v else None
    if weekly is None:
        m = re.search(r"每月[^0-9]{0,4}(\d+(?:\.\d+)?)\s*(?:个)?(?:小时|h)", n)
        if m:
            v = _num(m.group(1)); weekly = int(round((v or 0) / 4))
    if weekly is None:
        weekly = int(profile.get("weekly_hours", 10))
        assumptions.append(f"没有识别到每周投入，默认用你的画像每周 {weekly} 小时。")
    weekly = max(1, min(40, int(weekly)))

    confidence = "高" if direction_auto and not assumptions else ("中" if direction_auto else "低")
    return {
        "goal_text": text,
        "direction_id": rec["id"],
        "direction_name": rec["name"],
        "target_weeks": target_weeks,
        "weekly_hours": weekly,
        "direction_auto": direction_auto,
        "confidence": confidence,
        "assumptions": assumptions,
        "interpretation": f"目标：{rec['name']} · 期限：{target_weeks} 周 · 每周 {weekly} 小时",
        "constraints": [],
    }


def build_clarification_questions(parsed: dict) -> list[str]:
    """规则解析不确定时，列出应由 Agent 主动向用户确认的问题（不猜就当已知）。"""
    qs: list[str] = []
    for a in parsed.get("assumptions", []):
        if "方向" in a:
            qs.append("你的目标岗位或就业方向是什么？（例如：后端开发、数据分析、AI 产品经理）")
        elif "期限" in a:
            qs.append("你希望在多少周内完成这个目标？")
        elif "每周" in a:
            qs.append("你每周大约能投入多少小时学习？")
    return list(dict.fromkeys(qs))


def _glm_json(prompt: str, max_tokens: int = 500) -> dict | None:
    """GLM JSON 单次调用辅助；没有 key 或格式不对返回 None。"""
    if not get_glm_api_key():
        return None
    try:
        import requests

        r = requests.post(_llm_endpoint(), headers={"Authorization": "Bearer " + str(get_glm_api_key())},
                          json={"model": get_glm_model(), "messages": [{"role": "user", "content": prompt}],
                                "temperature": 0.2, "max_tokens": max_tokens}, timeout=20)
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", text, flags=re.S)
        return json.loads(m.group(0)) if m else None
    except Exception:
        return None


def parse_goal_text_llm(goal_text: str, profile: dict) -> dict | None:
    """LLM 目标澄清：从复杂句子抽方向/期限/每周小时/约束/需要追问的问题。

    校验不过（方向不存在或数值越界）就返回 None，由规则解析兜底；不会拿模型幻觉当数据。
    """
    if not (goal_text or "").strip() or not get_glm_api_key():
        return None
    all_recs = recommend_directions(profile)
    allowed = {r["id"] for r in all_recs}
    # 候选列表优先纳入规则命中和文本关键词命中的方向，再补 Top20，避免跨专业转行目标被截断
    candidates: list[dict] = []
    seen: set[str] = set()
    rule_hit = _match_direction(goal_text, all_recs)
    if rule_hit:
        candidates.append(rule_hit)
        seen.add(rule_hit["id"])
    norm_text = _norm(goal_text)
    for r in all_recs:
        if r["id"] in seen:
            continue
        if any(len(tok) >= 2 and _norm(tok) in norm_text for tok in re.split(r"[/（）()·、\-\s]+", r["name"])):
            candidates.append(r)
            seen.add(r["id"])
            if len(candidates) >= 15:
                break
    for r in all_recs[:20]:
        if r["id"] not in seen:
            candidates.append(r)
            seen.add(r["id"])
    candidate_text = "；".join(f"{r['id']}={r['name']}" for r in candidates[:30])
    prompt = (
        "你是目标学习 Agent 的目标理解模块。从用户句子里抽取目标信息，严格输出 JSON："
        '{"direction_id": "候选id或null", "target_weeks": 整数或null, "weekly_hours": 整数或null, '
        '"constraints": ["如在职备考/预算有限等"], "clarification": "还无法判断时向用户追问的一句问题或null"}\n'
        "如果候选方向里没有用户说的方向，direction_id 请填 null，不要硬套不相关方向。\n"
        f"候选方向：{candidate_text}\n用户：{goal_text}"
    )
    data = _glm_json(prompt, max_tokens=400)
    if not isinstance(data, dict):
        return None
    out = {}
    if data.get("direction_id") in allowed:
        out["direction_id"] = data["direction_id"]
    try:
        if data.get("target_weeks") is not None and 1 <= int(data["target_weeks"]) <= 104:
            out["target_weeks"] = int(data["target_weeks"])
    except Exception:
        pass
    try:
        if data.get("weekly_hours") is not None and 1 <= int(data["weekly_hours"]) <= 40:
            out["weekly_hours"] = int(data["weekly_hours"])
    except Exception:
        pass
    if isinstance(data.get("constraints"), list):
        out["constraints"] = [str(x)[:80] for x in data["constraints"][:5] if str(x).strip()]
    if data.get("clarification"):
        out["clarification"] = str(data["clarification"])[:300]
    return out or None


# ---------- 可选 LLM 决策 ----------

def _llm_endpoint() -> str:
    base = get_glm_base_url()
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def _llm_decide_next(goal_text: str, parsed: dict, observations: list[dict], allowed: list[str]) -> dict | None:
    """让 GLM 在允许的下一步工具中选一个（JSON only）。没有 Key 或失败返回 None → 规则回退。"""
    if not get_glm_api_key() or not allowed:
        return None
    try:
        import requests

        obs_text = json.dumps(observations[-3:], ensure_ascii=False)[:1800]
        prompt = (
            "你是目标学习 Agent 的规划器。只能从 allowed_tools 选一个下一步工具，"
            "不要编造事实；只输出严格 JSON：{\"tool\":\"...\",\"thought\":\"一句中文理由\"}。\n"
            f"用户目标：{goal_text}\n已解析：{json.dumps(parsed, ensure_ascii=False)}\n"
            f"此前观测：{obs_text}\nallowed_tools：{allowed}"
        )
        r = requests.post(_llm_endpoint(), headers={"Authorization": "Bearer " + str(get_glm_api_key())},
                          json={"model": get_glm_model(), "messages": [{"role": "user", "content": prompt}],
                                "temperature": 0.2, "max_tokens": 300}, timeout=20)
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            return None
        data = json.loads(m.group(0))
        if data.get("tool") in allowed:
            return {"tool": data["tool"], "thought": str(data.get("thought", "LLM 选择的下一步"))[:300]}
    except Exception:
        return None
    return None


def _policy_next(used: set[str]) -> dict | None:
    for name, thought in POLICY:
        if name not in used:
            return {"tool": name, "thought": thought}
    return None


def summarize_agent_memory(runs: list[dict] | None, limit: int = 5) -> dict:
    """把过去 cc_agent_runs 变成可读的短期经验：最近目标、可行率、最后一次方向。"""
    runs = list(runs or [])[:limit]
    if not runs:
        return {"count": 0, "recent_goals": [], "last_direction_id": None, "pass_rate": None}
    ok = sum(1 for r in runs if (r.get("evaluation") or {}).get("passed"))
    recent = []
    last_dir = None
    for r in runs:
        parsed = r.get("parsed") or {}
        if last_dir is None and parsed.get("direction_id"):
            last_dir = parsed.get("direction_id")
        recent.append({"goal_text": str(r.get("goal_text", ""))[:80],
                       "direction_name": parsed.get("direction_name", ""),
                       "status": r.get("status", ""), "passed": (r.get("evaluation") or {}).get("passed")})
    return {"count": len(runs), "recent_goals": recent[:3], "last_direction_id": last_dir,
            "pass_rate": round(ok / len(runs), 2)}


def _merge_llm_parse(parsed: dict, llm_out: dict | None, profile: dict) -> dict:
    """用 LLM 解析结果覆盖规则结果中校验通过的字段，并保留规则 assumptions。"""
    if not llm_out:
        return parsed
    p = dict(parsed)
    recs = recommend_directions(profile)
    if llm_out.get("direction_id"):
        rec = next((r for r in recs if r["id"] == llm_out["direction_id"]), None)
        if rec:
            p["direction_id"] = rec["id"]
            p["direction_name"] = rec["name"]
            p["direction_auto"] = True
            p["assumptions"] = [a for a in p.get("assumptions", []) if "方向" not in a]
    if llm_out.get("target_weeks"):
        p["target_weeks"] = int(llm_out["target_weeks"])
        p["assumptions"] = [a for a in p.get("assumptions", []) if "期限" not in a]
    if llm_out.get("weekly_hours"):
        p["weekly_hours"] = int(llm_out["weekly_hours"])
        p["assumptions"] = [a for a in p.get("assumptions", []) if "每周" not in a]
    if llm_out.get("constraints"):
        p["constraints"] = list(llm_out["constraints"])
    if llm_out.get("clarification"):
        p["clarification"] = str(llm_out["clarification"])
    p["confidence"] = "高" if p.get("direction_auto") and not p.get("assumptions") else ("中" if p.get("direction_auto") else "低")
    p["interpretation"] = f"目标：{p['direction_name']} · 期限：{p['target_weeks']} 周 · 每周 {p['weekly_hours']} 小时"
    return p


def run_goal_agent(goal_text: str, profile: dict, max_steps: int = AGENT_MAX_STEPS,
                   use_llm: bool | None = None, memory_runs: list[dict] | None = None) -> dict:
    """运行一次可审计的目标学习 Agent：目标理解 → 选工具 → 观察 → 计划 → 评估。"""
    if use_llm is None:
        use_llm = bool(get_glm_api_key())
    parsed = parse_goal_text(goal_text, profile)
    parse_source = "rule"
    if use_llm:
        _llm_parsed = parse_goal_text_llm(goal_text, profile)
        if _llm_parsed:
            parsed = _merge_llm_parse(parsed, _llm_parsed, profile)
            parse_source = "llm"
    memory_used = summarize_agent_memory(memory_runs)
    if not parsed.get("direction_auto") and memory_used.get("last_direction_id"):
        # 短期记忆：重新说“帮我把计划重排一下”这类省略目标的话，沿用上次方向
        rec = next((r for r in recommend_directions(profile) if r["id"] == memory_used["last_direction_id"]), None)
        if rec:
            parsed = dict(parsed)
            parsed["direction_id"], parsed["direction_name"], parsed["direction_auto"] = rec["id"], rec["name"], True
            parsed["assumptions"] = [a for a in parsed.get("assumptions", []) if "方向" not in a]
            parsed["interpretation"] = f"目标：{rec['name']} · 期限：{parsed['target_weeks']} 周 · 每周 {parsed['weekly_hours']} 小时"
    registry = ToolRegistry(profile)
    used: set[str] = set()
    steps: list[dict] = []
    llm_used = 0
    llm_call_budget = 3
    budget = max(1, min(int(max_steps), AGENT_MAX_STEPS))

    for i in range(1, budget + 1):
        remaining = [n for n in POLICY_NAMES if n not in used and (n != "evaluate_goal" or registry.draft is not None)]
        allowed = remaining + (["finish"] if registry.draft else [])
        chosen = None
        if use_llm and remaining and llm_used < llm_call_budget:
            chosen = _llm_decide_next(goal_text, parsed, steps, allowed)
        source = "llm" if chosen else "policy"
        if chosen is None:
            if remaining:
                next_choice = _policy_next(used)
                # 防止 LLM 选了不对的下一步：统一对工具顺序做规则兜底
                chosen = next_choice
            else:
                break
        else:
            llm_used += 1
        name = chosen["tool"] if isinstance(chosen, dict) else str(chosen)
        if name == "finish":
            break
        if name not in POLICY_NAMES or name in used:
            continue
        args: dict = {}
        if name == "recommend_directions":
            args = {"limit": 3}
        elif name == "search_courses":
            args = {"direction_id": parsed["direction_id"], "limit": 3}
        elif name == "build_learning_plan":
            args = {"direction_id": parsed["direction_id"], "target_weeks": parsed["target_weeks"],
                    "weekly_hours": parsed["weekly_hours"], "goal_text": goal_text}
        try:
            obs = registry.call(name, args)
            ok = "error" not in obs
        except Exception as e:  # 工具错误也要留在轨迹里，供下一轮修正
            obs = {"error": str(e)[:300]}
            ok = False
        steps.append({"step": i, "thought": chosen.get("thought", "") if isinstance(chosen, dict) else "",
                      "decision_source": source, "tool": name, "arguments": args, "observation": obs, "ok": ok})
        used.add(name)

    draft = registry.draft
    run = {
        "run_id": f"run-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "goal_text": goal_text,
        "parsed": parsed,
        "parse_source": parse_source,
        "steps": steps,
        "draft": draft,
        "evaluation": evaluate_plan(draft) if draft else {"passed": False},
        "decision_source": "llm+policy" if llm_used else "rule",
        "clarification_questions": build_clarification_questions(parsed),
        "memory_used": memory_used,
        "guardrails": {"max_steps": budget, "steps_used": len(steps), "llm_call_budget": llm_call_budget,
                       "llm_calls": llm_used, "tool_errors": sum(1 for s in steps if not s.get("ok"))},
        "status": "completed" if draft else "failed",
    }
    return run


# ---------- 效果评估 ----------

def evaluate_plan(draft: dict) -> dict:
    """对一次规划结果做可量化评估（非主观打分）。"""
    if not draft:
        return {"passed": False, "criteria": "无计划"}
    gap_weeks = int(draft.get("estimated_weeks", 0)) - int(draft.get("target_weeks", 0))
    passed = bool(draft.get("feasible"))
    return {"passed": passed, "on_track": passed, "completion_est": 1.0 if passed else 0.0,
            "weeks_gap": gap_weeks, "required_weekly": draft.get("required_weekly"),
            "min_feasible_weeks": draft.get("min_feasible_weeks"),
            "criteria": "预计周数 ≤ 目标周数 = 可行；否则给出 required_weekly/min_feasible_weeks 调整建议。"}


def evaluate_goal_health(goal: dict, profile: dict, progress: dict, today: date | None = None) -> dict:
    """用打卡数据评估目标执行健康度：完成率、时间进度、差距、风险。"""
    rev = review_goal(goal, profile, progress, today=today)
    gap = float(rev["gap"])
    if rev["status"] in ("正常", "领先", "刚启动"):
        risk = "低"
    elif rev["status"] == "落后":
        risk = "高"
    else:
        risk = "中"
    return {"status": rev["status"], "completion_rate": rev["progress_pct"] / 100,
            "time_elapsed_rate": rev["time_pct"] / 100, "progress_gap": gap,
            "on_track": rev["status"] in ("正常", "领先", "刚启动"), "risk": risk,
            "criteria": "完成进度与时间进度差 >10 个百分点=落后；±10 内=正常；<-10=领先"}


# ---------- 运行记忆 ----------

def save_agent_run(run: dict, user_id: str | None = None) -> None:
    """把一次运行写入会话记忆；登录用户同时写 cc_agent_runs。"""
    try:
        import streamlit as st
        runs = st.session_state.setdefault("agent_runs", [])
        runs.insert(0, run)
        del runs[20:]
    except Exception:
        pass
    try:
        from .database import is_database_configured, save_agent_run_record
        if user_id and is_database_configured():
            save_agent_run_record(str(user_id), run)
    except Exception:
        pass


def list_agent_runs(user_id: str | None = None, limit: int = 20) -> list[dict]:
    """读取最近 Agent 运行：登录用户优先读 DB，失败或游客读当前会话。"""
    try:
        from .database import is_database_configured, load_agent_runs
        if user_id and is_database_configured():
            out = load_agent_runs(str(user_id), limit)
            if out:
                return out
    except Exception:
        pass
    try:
        import streamlit as st
        return st.session_state.get("agent_runs", [])[:limit]
    except Exception:
        return []


# ---------- 主动提醒（页面打开 / 打卡后自动跑触发器） ----------

def build_goal_nudges(goal: dict | None, profile: dict, progress: dict, today: date | None = None) -> list[dict]:
    """根据目标状态生成主动提醒：落后、断签、临近截止、周复盘。

    Streamlit 没有常驻后台进程，所以由页面每次打开 / 打卡后自动调用这些触发器；返回的文案直接展示。
    """
    if not goal or goal.get("status") != "active":
        return []
    today = today or date.today()
    try:
        start = date.fromisoformat(str(goal.get("start_date", ""))[:10])
    except Exception:
        return []
    days = max(0, (today - start).days)
    target_weeks = max(1, int(goal.get("target_weeks", 12)))
    days_left = target_weeks * 7 - days
    rev = review_goal(goal, profile, progress, today=today)
    out: list[dict] = []
    if rev["status"] == "落后":
        out.append({"kind": "behind", "level": "warning",
                    "message": f"⏰ 学习进度落后：完成 {rev['progress_pct']:.0f}% / 时间进度 {rev['time_pct']:.0f}%。{rev['advice']}"})
    if rev["status"] == "已到期限":
        out.append({"kind": "overdue", "level": "error", "message": "📅 今天已是目标截止日，可以复盘或把目标周期延长后重新规划。"})
    elif 0 < days_left <= 7:
        out.append({"kind": "deadline", "level": "warning", "message": f"⏳ 距离目标截止只剩 {days_left} 天，请优先完成本周任务。"})
    # 连续没打卡：取期间最后一次打卡日期
    dates = []
    for c in progress.get("checkins", []):
        try:
            d = date.fromisoformat(str(c.get("date", ""))[:10])
            if d >= start:
                dates.append(d)
        except Exception:
            pass
    idle = days if not dates else (today - max(dates)).days
    if days >= 3 and idle >= 3:
        out.append({"kind": "idle", "level": "warning", "message": f"💤 已经 {idle} 天没有学习打卡了，今天先学 20 分钟也算重启。"})
    if days > 0 and days % 7 == 0:
        out.append({"kind": "weekly_review", "level": "info", "message": f"🗓️ 第 {days // 7} 周复盘日：看看本周完成率，再决定下一周怎么排。"})
    return out
