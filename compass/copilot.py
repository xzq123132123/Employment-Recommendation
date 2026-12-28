# -*- coding: utf-8 -*-
"""Career Compass 自主规划智能体内核：GLM 原生 Function Calling ReAct 循环 + 规则兜底。

设计原则：
1. 纯 Python 实现，不强依赖 Streamlit，便于单元测试与审计。
2. 配置 GLM API Key 时优先走 OpenAI 兼容的 `tools`（Function Calling）多步 ReAct 循环：
   LLM 自主决定调用哪些工具、查看工具真实返回后再决定下一步（最多 5 步）或直接回答。
3. 未配置 Key 或模型接口不支持/调用异常时，无缝降级到确定性规则路由，保证 100% 可用。
4. 支持完整画像增删改、300 方向匹配/对比、1600 课程全库检索、目标草稿/复盘/重排/完成/放弃、
   学习打卡自动复盘、真实招聘 JD 技能缺口分析与补课排期、以及 Word/PDF 报告导出。
"""
from __future__ import annotations

import copy
import json
import re
from datetime import date
from typing import Callable

from .advisor import (
    MAX_CONTEXT_TURNS,
    _apply_profile_updates,
    _course_detail_answer,
    _find_course,
    _find_direction_ids,
    _glm_endpoint,
    _recent_history,
    _resolve_focus_direction,
    _skill_in_text,
    answer_question,
    stream_glm_answer,
)
from .agent_loop import build_goal_nudges, evaluate_goal_health, parse_goal_text
from .data import (
    all_interest_options,
    all_skill_names,
    course_by_id,
    direction_by_id,
    load_courses,
    load_directions,
    load_major_options,
)
from .database import get_glm_api_key, get_glm_base_url, get_glm_model
from .engine import (
    build_learning_plan,
    get_covered_skills,
    match_level,
    next_courses,
    recommend_directions,
    summary_line,
)
from .goal_agent import auto_review_after_checkin, build_goal_plan, replan_goal, review_goal
from .state import DEFAULT_PROFILE

MAX_REACT_STEPS = 5

# 常见招聘 JD 缩写/别名 → 知识库技能标签映射
_JD_SKILL_SYNONYMS: dict[str, list[str]] = {
    "golang": ["Go"],
    "k8s": ["Kubernetes", "容器"],
    "js": ["JavaScript"],
    "ts": ["TypeScript"],
    "postgres": ["SQL", "数据库"],
    "postgresql": ["SQL", "数据库"],
    "mysql": ["SQL", "数据库"],
    "redis": ["Redis", "缓存"],
    "llm": ["大模型", "Prompt工程", "RAG"],
    "rag": ["RAG"],
    "pytorch": ["PyTorch"],
    "tensorflow": ["TensorFlow"],
    "vue": ["Vue"],
    "react": ["React"],
    "spring": ["Spring Boot", "Java"],
    "springboot": ["Spring Boot", "Java"],
    "fastapi": ["FastAPI", "Python"],
    "docker": ["Docker"],
    "linux": ["Linux"],
    "git": ["Git"],
    "excel": ["Excel"],
    "tableau": ["Tableau"],
    "figma": ["Figma"],
}

COPILOT_TOOL_SPECS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "update_profile",
            "description": "更新用户的个人画像：支持修改学历、专业、每周学习小时、目标周数，以及新增或删除技能、已学课程、兴趣方向。",
            "parameters": {
                "type": "object",
                "properties": {
                    "education": {"type": "string", "description": "学历：大专 / 本科 / 硕士 / 博士"},
                    "major_name": {"type": "string", "description": "专业名称（支持 1026 个本/硕专业）"},
                    "add_skills": {"type": "array", "items": {"type": "string"}, "description": "要新增的自评技能"},
                    "remove_skills": {"type": "array", "items": {"type": "string"}, "description": "要从画像中移除的技能"},
                    "add_courses": {"type": "array", "items": {"type": "string"}, "description": "要标记为已学的课程名或课程ID"},
                    "remove_courses": {"type": "array", "items": {"type": "string"}, "description": "要取消已学的课程名或课程ID"},
                    "add_interests": {"type": "array", "items": {"type": "string"}, "description": "要新增的兴趣方向类别"},
                    "remove_interests": {"type": "array", "items": {"type": "string"}, "description": "要移除的兴趣方向类别"},
                    "weekly_hours": {"type": "integer", "description": "每周可投入学习小时数（1-40）"},
                    "target_weeks": {"type": "integer", "description": "期望目标周期周数（4-52）"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_directions",
            "description": "按当前画像对 300 个就业方向做四维匹配度打分排行，返回 Top N 方向、分数、缺口技能与预计学完周数。",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "返回前几个方向，默认 5"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_directions",
            "description": "横向对比 2-4 个指定就业方向：综合匹配度、各维度得分、核心技能缺口，以及按当前每周学时预计需要多少周学完。",
            "parameters": {
                "type": "object",
                "properties": {
                    "direction_names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "要对比的方向名称或简称列表，如 ['前端开发', '数据分析']",
                    },
                },
                "required": ["direction_names"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_course_catalog",
            "description": "在 1600 门全量课程库中按关键词、方向或阶段检索课程。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "课程名、技能或主题关键词，如 RAG、Redis、微积分"},
                    "direction_name": {"type": "string", "description": "可选：限定某个就业方向"},
                    "stage": {"type": "integer", "description": "可选：阶段 1(基础)/2(进阶)/3(项目)/4(求职)"},
                    "limit": {"type": "integer", "description": "返回条数，默认 6"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_course_detail",
            "description": "查询某一门具体课程的详细介绍与学习包（学习目标、核心知识点、章节顺序、动手任务、搜索关键词）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "course_name": {"type": "string", "description": "课程名称或课程ID"},
                },
                "required": ["course_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "next_recommended_courses",
            "description": "按先修满足、技能缺口覆盖、阶段和学时，推荐某个方向下一步最该先学的几门课。",
            "parameters": {
                "type": "object",
                "properties": {
                    "direction_name": {"type": "string", "description": "就业方向名（留空则用当前聚焦方向）"},
                    "limit": {"type": "integer", "description": "推荐门数，默认 4"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_goal_draft",
            "description": "为一个目标方向生成可执行周学习计划草稿与可行性诊断；若周期偏紧会自动计算建议周学时与顺延周数方案，并在界面弹出确认卡片供用户一键启动。",
            "parameters": {
                "type": "object",
                "properties": {
                    "direction_name": {"type": "string", "description": "目标方向名称"},
                    "target_weeks": {"type": "integer", "description": "目标周数（1-104）"},
                    "weekly_hours": {"type": "integer", "description": "每周投入小时数（1-40）"},
                    "goal_text": {"type": "string", "description": "一句话目标描述"},
                },
                "required": ["direction_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "manage_goal_status",
            "description": "管理用户当前进行中的学习目标：review(复盘健康度)、replan(按剩余周数重排计划)、complete(请求确认完成目标)、abandon(请求确认放弃目标)。",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["review", "replan", "complete", "abandon"],
                        "description": "操作类型",
                    },
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_checkin",
            "description": "记录一次学习时长打卡（只记分钟数，不自动标记课程已学完）；若有进行中目标会自动复盘并在落后时重排。",
            "parameters": {
                "type": "object",
                "properties": {
                    "course_name": {"type": "string", "description": "学习的课程名（可留空，默认当前下一门推荐课）"},
                    "minutes": {"type": "integer", "description": "学习时长（分钟，默认 30）"},
                    "note": {"type": "string", "description": "打卡备注"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_jd_gap",
            "description": "分析用户粘贴的真实招聘岗位 JD：抽取岗位核心技能，对比当前画像算出匹配率与技能缺口，并从 1600 门课程库匹配最对口的补课清单。",
            "parameters": {
                "type": "object",
                "properties": {
                    "jd_text": {"type": "string", "description": "岗位 JD 原文"},
                    "role_title": {"type": "string", "description": "可选：岗位名称"},
                },
                "required": ["jd_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "prepare_report_export",
            "description": "为用户准备基于最新画像、推荐方向与目标计划的 Word (.docx) 和 PDF (.pdf) 规划报告下载按钮。",
            "parameters": {
                "type": "object",
                "properties": {
                    "direction_name": {"type": "string", "description": "可选：报告重点分析的方向名"},
                },
            },
        },
    },
]


def _extract_minutes(text: str) -> int:
    """从自然语言提取学习分钟数，如「45分钟」「1.5小时」「半小时」，默认 30。"""
    t = text.replace(" ", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:分钟|分|min)", t, re.I)
    if m:
        return max(1, min(600, int(round(float(m.group(1))))))
    if "半小时" in t or "半个小时" in t:
        return 30
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:个)?(?:小时|h)", t, re.I)
    if m:
        return max(1, min(600, int(round(float(m.group(1)) * 60))))
    return 30


def _resolve_direction_by_name(name: str | None, recs: list[dict]) -> dict | None:
    if not (name or "").strip():
        return None
    raw = str(name).strip()
    low = raw.lower()
    for r in recs:
        if r["id"].lower() == low or r["name"].lower() == low:
            return r
    found_ids = _find_direction_ids(raw)
    if found_ids:
        by_id = {r["id"]: r for r in recs}
        if found_ids[0] in by_id:
            return by_id[found_ids[0]]
    parsed = parse_goal_text(raw, DEFAULT_PROFILE)
    if parsed.get("direction_auto"):
        return next((r for r in recs if r["id"] == parsed["direction_id"]), None)
    return None


def _resolve_course_by_name(name: str | None) -> dict | None:
    if not (name or "").strip():
        return None
    raw = str(name).strip()
    direct = course_by_id(raw)
    if direct:
        return direct
    found = _find_course(raw)
    if found:
        return found
    low = raw.lower()
    for c in load_courses():
        if low in c["name"].lower():
            return c
    return None


def _extract_jd_skills(jd_text: str) -> list[str]:
    """从真实岗位 JD 文本中提取知识库技能标签（词边界匹配 + 常见技术缩写同义词）。"""
    low = (jd_text or "").lower()
    all_skills = all_skill_names()
    skill_set = set(all_skills)
    matched: list[str] = []

    for s in all_skills:
        if len(s) >= 2 and _skill_in_text(s, low) and s not in matched:
            matched.append(s)

    for alias, targets in _JD_SKILL_SYNONYMS.items():
        if _skill_in_text(alias, low):
            for tgt in targets:
                if tgt in skill_set and tgt not in matched:
                    matched.append(tgt)
    return matched


def _is_jd_text(text: str) -> bool:
    t = text.strip()
    if any(k in t.lower() for k in ("jd", "岗位职责", "任职要求", "职位描述", "招聘要求", "岗位要求")):
        return True
    return len(t) >= 80 and sum(1 for k in ("熟悉", "精通", "掌握", "负责", "本科", "优先", "经验", "能力") if k in t) >= 3


def _is_checkin_intent(text: str) -> bool:
    if any(k in text for k in ("打卡", "记一下学习", "记录学习")):
        return True
    if any(k in text for k in ("今天学了", "刚学了", "学习了")) and re.search(r"(\d+|半)\s*(?:分钟|分|小时|个小时|h|min)", text, re.I):
        return True
    return False


def _is_goal_create_intent(text: str) -> bool:
    has_goal_verb = any(k in text for k in ("制定", "定一个", "定个", "新建目标", "开启目标", "帮我规划", "做个计划", "排个计划", "冲刺", "转行"))
    has_horizon = bool(re.search(r"(\d+|[一二两三四五六七八九十]+|半)\s*(?:周|星期|个月|月|年|天)", text))
    has_target = any(k in text for k in ("目标", "实习", "秋招", "春招", "转行", "上岸", "求职"))
    return (has_goal_verb and (has_horizon or has_target or bool(_find_direction_ids(text)))) or (
        has_horizon and (has_target or bool(_find_direction_ids(text))) and "这周" not in text
    )


def _is_replan_intent(text: str) -> bool:
    return any(k in text for k in ("重排", "重新规划", "重新排", "调整计划", "调整节奏"))


def _is_review_intent(text: str) -> bool:
    return any(k in text for k in ("复盘", "目标进度", "进度怎么样", "落后", "健康度", "完成率"))


def _is_export_intent(text: str) -> bool:
    return any(k in text for k in ("导出", "生成报告", "下载报告", "pdf", "word", "docx"))


def _is_remove_skill_intent(text: str) -> bool:
    return any(k in text for k in ("删掉", "删除", "去掉", "移除", "取消")) and any(k in text for k in ("技能", "已学", "课程", "画像"))


def _is_goal_lifecycle_intent(text: str) -> str | None:
    if any(k in text for k in ("放弃目标", "取消目标", "删掉目标", "删除目标", "不要这个目标")):
        return "abandon"
    if any(k in text for k in ("完成目标", "目标已完成", "结束目标", "标记目标完成")):
        return "complete"
    return None


def _is_catalog_search_intent(text: str) -> bool:
    return any(k in text for k in ("搜一下", "搜索", "查一下", "有没有", "相关的课", "哪些课")) and any(
        k in text for k in ("课", "课程", "学习包")
    )


class CopilotRuntime:
    """一次智能体回合的工具执行上下文：共享实时状态、收集可审计步骤与 UI 交互卡片。"""

    def __init__(
        self,
        profile: dict,
        goal: dict | None = None,
        progress: dict | None = None,
        selected_direction_id: str | None = None,
        checkin_fn: Callable[[str, int, str], dict] | None = None,
        complete_fn: Callable[[str], dict] | None = None,
        today: date | None = None,
        on_step: Callable[[dict], None] | None = None,
    ):
        self.profile = copy.deepcopy(profile)
        self.goal = copy.deepcopy(goal) if goal else None
        self.progress = copy.deepcopy(progress) if progress is not None else {"checkins": [], "completed_courses": []}
        self.selected_direction_id = selected_direction_id
        self.checkin_fn = checkin_fn
        self.complete_fn = complete_fn
        self.today = today
        self.on_step = on_step
        self.steps: list[dict] = []
        self.cards: list[dict] = []
        self.changes: list[str] = []
        self.profile_changed = False
        self.goal_changed = False

    def add_step(self, tool: str, label: str, arguments: dict, summary: str, ok: bool = True) -> dict:
        stp = {
            "step": len(self.steps) + 1,
            "tool": tool,
            "label": label,
            "arguments": arguments,
            "summary": summary,
            "ok": ok,
        }
        self.steps.append(stp)
        if self.on_step is not None:
            try:
                self.on_step(stp)
            except Exception:
                pass
        return stp

    def _add_card(self, card: dict) -> None:
        # 避免同类型重复堆叠（如连续两次 recommend_directions 保留最新一次）
        ctype = card.get("type")
        if ctype in ("export_report", "goal_draft", "goal_review", "goal_action_confirm", "jd_gap"):
            self.cards = [c for c in self.cards if c.get("type") != ctype]
        self.cards.append(card)

    def _focus_direction(self, direction_name: str | None = None) -> dict:
        recs = recommend_directions(self.profile)
        resolved = _resolve_direction_by_name(direction_name, recs)
        if resolved:
            self.selected_direction_id = resolved["id"]
            return resolved
        if self.goal and self.goal.get("direction_id"):
            grec = next((r for r in recs if r["id"] == self.goal["direction_id"]), None)
            if grec:
                self.selected_direction_id = grec["id"]
                return grec
        if self.selected_direction_id:
            srec = next((r for r in recs if r["id"] == self.selected_direction_id), None)
            if srec:
                return srec
        self.selected_direction_id = recs[0]["id"]
        return recs[0]

    def execute_tool(self, name: str, args: dict | None = None) -> dict:
        args = dict(args or {})

        if name == "update_profile":
            ch: list[str] = []
            edu = args.get("education")
            if edu in ("大专", "本科", "硕士", "博士") and self.profile.get("education") != edu:
                self.profile["education"] = edu
                ch.append(f"学历 → {edu}")

            major_name = args.get("major_name")
            if major_name:
                majors = sorted(load_major_options(), key=lambda x: len(x["name"]), reverse=True)
                hit_m = next((m for m in majors if m["name"] == major_name), None) or next(
                    (m for m in majors if str(major_name) in m["name"] or m["name"] in str(major_name)), None
                )
                if hit_m and self.profile.get("major_id") != hit_m["id"]:
                    self.profile["major_id"] = hit_m["id"]
                    ch.append(f"专业 → {hit_m['name']}")

            known_skills = {s.lower(): s for s in all_skill_names()}
            for s in args.get("add_skills") or []:
                canon = known_skills.get(str(s).strip().lower(), str(s).strip())
                if canon and canon not in self.profile.get("skills", []):
                    self.profile.setdefault("skills", []).append(canon)
                    ch.append(f"技能 +{canon}")
            for s in args.get("remove_skills") or []:
                low_s = str(s).strip().lower()
                before = list(self.profile.get("skills", []))
                kept = [x for x in before if x.lower() != low_s]
                if len(kept) < len(before):
                    self.profile["skills"] = kept
                    ch.append(f"技能 -{s}")

            for cname in args.get("add_courses") or []:
                c = _resolve_course_by_name(cname)
                if c and c["id"] not in self.profile.get("learned_courses", []):
                    self.profile.setdefault("learned_courses", []).append(c["id"])
                    if self.complete_fn is not None:
                        self.progress = self.complete_fn(c["id"])
                    ch.append(f"已学 +《{c['name']}》")
            for cname in args.get("remove_courses") or []:
                c = _resolve_course_by_name(cname)
                if c and c["id"] in self.profile.get("learned_courses", []):
                    self.profile["learned_courses"] = [x for x in self.profile["learned_courses"] if x != c["id"]]
                    ch.append(f"取消已学 《{c['name']}》")

            valid_interests = set(all_interest_options())
            for it in args.get("add_interests") or []:
                if it in valid_interests and it not in self.profile.get("interests", []):
                    self.profile.setdefault("interests", []).append(it)
                    ch.append(f"兴趣 +{it}")
            for it in args.get("remove_interests") or []:
                if it in self.profile.get("interests", []):
                    self.profile["interests"] = [x for x in self.profile["interests"] if x != it]
                    ch.append(f"兴趣 -{it}")

            if args.get("weekly_hours") is not None:
                try:
                    wh = max(1, min(40, int(args["weekly_hours"])))
                    if self.profile.get("weekly_hours") != wh:
                        self.profile["weekly_hours"] = wh
                        ch.append(f"每周投入 → {wh} 小时")
                except Exception:
                    pass
            if args.get("target_weeks") is not None:
                try:
                    tw = max(4, min(52, int(args["target_weeks"])))
                    if self.profile.get("target_weeks") != tw:
                        self.profile["target_weeks"] = tw
                        ch.append(f"目标周期 → {tw} 周")
                except Exception:
                    pass

            if ch:
                self.profile_changed = True
                self.changes.extend(ch)
            summary = "；".join(ch) if ch else "画像无变动"
            self.add_step("update_profile", "更新个人画像", args, summary)
            return {"updated": bool(ch), "changes": ch, "profile_summary": summary_line(self.profile)}

        if name == "recommend_directions":
            limit = max(1, min(10, int(args.get("limit", 5) or 5)))
            recs = recommend_directions(self.profile)[:limit]
            out_items = []
            for r in recs:
                pl = build_learning_plan(self.profile, r["id"])
                out_items.append({
                    "id": r["id"],
                    "name": r["name"],
                    "score": r["total_score"],
                    "level": match_level(r["total_score"]),
                    "missing_skills": r["missing_skills"][:6],
                    "estimated_weeks": pl["estimated_weeks"],
                    "pending_hours": pl["total_hours"],
                })
            self.add_step(
                "recommend_directions",
                "四维匹配度全量排序（300 个方向）",
                {"limit": limit},
                "Top 3：" + "、".join(f"{x['name']}({x['score']:.0f}%)" for x in out_items[:3]),
            )
            self._add_card({"type": "directions_list", "title": "为你推荐 Top 方向", "items": recs[:3]})
            return {"top_directions": out_items}

        if name == "compare_directions":
            names = list(args.get("direction_names") or [])
            recs = recommend_directions(self.profile)
            compared = []
            seen: set[str] = set()
            for nm in names[:4]:
                r = _resolve_direction_by_name(nm, recs)
                if r and r["id"] not in seen:
                    seen.add(r["id"])
                    compared.append(r)
            if len(compared) < 2:
                for r in recs:
                    if r["id"] not in seen:
                        seen.add(r["id"])
                        compared.append(r)
                    if len(compared) >= 2:
                        break
            details = []
            for r in compared:
                pl = build_learning_plan(self.profile, r["id"])
                details.append({
                    "id": r["id"],
                    "name": r["name"],
                    "total_score": r["total_score"],
                    "major_score": r["major_score"],
                    "knowledge_score": r["knowledge_score"],
                    "education_score": r["education_score"],
                    "interest_score": r["interest_score"],
                    "missing_skills": r["missing_skills"],
                    "pending_courses": pl["pending_count"],
                    "pending_hours": pl["total_hours"],
                    "estimated_weeks": pl["estimated_weeks"],
                    "weekly_hours_basis": pl["weekly_hours"],
                })
            self.add_step(
                "compare_directions",
                "多方向四维打分与周期对比",
                {"directions": [d["name"] for d in details]},
                " vs ".join(f"{d['name']}({d['total_score']:.0f}%/{d['estimated_weeks']}周)" for d in details),
            )
            self._add_card({"type": "directions_list", "title": "方向对比结果", "items": compared})
            return {"compared": details}

        if name == "search_course_catalog":
            kw = str(args.get("keyword", "") or "").strip().lower()
            dir_name = args.get("direction_name")
            stage = args.get("stage")
            limit = max(1, min(10, int(args.get("limit", 6) or 6)))
            dir_id = None
            if dir_name:
                d_hit = _resolve_direction_by_name(dir_name, recommend_directions(self.profile))
                dir_id = d_hit["id"] if d_hit else None
            hits = []
            for c in load_courses():
                if dir_id and dir_id not in c.get("directions", []):
                    continue
                if stage is not None:
                    try:
                        if int(c.get("stage", 0)) != int(stage):
                            continue
                    except Exception:
                        pass
                if kw:
                    hay = (c["name"] + " " + c.get("summary", "") + " " + c.get("brief", "") + " " + " ".join(c.get("skills", []))).lower()
                    if kw not in hay:
                        continue
                hits.append(c)
            hits.sort(key=lambda c: (0 if c.get("content_status") == "full" else 1, c.get("stage", 9), c.get("hours", 99)))
            top_hits = hits[:limit]
            self.add_step(
                "search_course_catalog",
                "检索 1600 门全量课程库",
                {"keyword": kw, "direction": dir_name or ""},
                f"命中 {len(hits)} 门，返回前 {len(top_hits)} 门",
            )
            if top_hits:
                self._add_card({"type": "next_courses", "direction_id": dir_id or "", "courses": top_hits[:4]})
            return {
                "total_matched": len(hits),
                "courses": [
                    {
                        "id": c["id"],
                        "name": c["name"],
                        "stage": c.get("stage"),
                        "hours": c.get("hours"),
                        "level": c.get("level"),
                        "skills": c.get("skills", []),
                        "summary": c.get("summary", ""),
                        "has_learning_pack": c.get("content_status") == "full",
                    }
                    for c in top_hits
                ],
            }

        if name == "get_course_detail":
            c = _resolve_course_by_name(args.get("course_name"))
            if not c:
                self.add_step("get_course_detail", "查询课程详情", args, "未找到匹配课程", ok=False)
                return {"error": f"未找到课程：{args.get('course_name', '')}"}
            self.add_step("get_course_detail", "读取课程学习包", {"course": c["name"]}, f"命中《{c['name']}》({c.get('hours', 0)}h)")
            self._add_card({"type": "course_card", "course_id": c["id"]})
            return {
                "id": c["id"],
                "name": c["name"],
                "hours": c.get("hours"),
                "level": c.get("level"),
                "skills": c.get("skills", []),
                "brief": c.get("brief") or c.get("summary", ""),
                "learning_pack": c.get("learning_pack") or {},
                "detail_markdown": _course_detail_answer(c),
            }

        if name == "next_recommended_courses":
            focus = self._focus_direction(args.get("direction_name"))
            limit = max(1, min(8, int(args.get("limit", 4) or 4)))
            nxt = next_courses(self.profile, focus["id"], limit)
            self.add_step(
                "next_recommended_courses",
                "检索下一步优先课程",
                {"direction": focus["name"]},
                f"推荐 {len(nxt)} 门：" + ("、".join(c["name"] for c in nxt[:3]) or "全部已学"),
            )
            if nxt:
                self._add_card({"type": "next_courses", "direction_id": focus["id"], "courses": nxt[:4]})
            return {
                "direction": focus["name"],
                "match_score": focus["total_score"],
                "courses": [
                    {"id": c["id"], "name": c["name"], "hours": c.get("hours"), "level": c.get("level"), "skills": c.get("skills", []), "summary": c.get("summary", "")}
                    for c in nxt
                ],
            }

        if name == "create_goal_draft":
            focus = self._focus_direction(args.get("direction_name"))
            target_weeks = max(1, min(104, int(args.get("target_weeks") or self.profile.get("target_weeks", 12))))
            weekly_hours = max(1, min(40, int(args.get("weekly_hours") or self.profile.get("weekly_hours", 10))))
            goal_text = str(args.get("goal_text") or "").strip() or f"{target_weeks} 周内完成 {focus['name']} 学习目标（每周 {weekly_hours} 小时）"
            draft = build_goal_plan(self.profile, focus["id"], target_weeks, weekly_hours, goal_text=goal_text)
            parsed = {
                "direction_id": focus["id"],
                "direction_name": focus["name"],
                "target_weeks": target_weeks,
                "weekly_hours": weekly_hours,
                "confidence": "高",
                "interpretation": f"目标：{focus['name']} · 期限：{target_weeks} 周 · 每周 {weekly_hours} 小时",
            }
            self.add_step(
                "create_goal_draft",
                "生成周学习计划与可行性诊断",
                {"direction": focus["name"], "target_weeks": target_weeks, "weekly_hours": weekly_hours},
                f"{focus['name']} · 待学 {draft['total_hours']}h · 预计 {draft['estimated_weeks']} 周 · {'可行' if draft['feasible'] else '偏紧'}",
            )
            self._add_card({"type": "goal_draft", "draft": draft, "parsed": parsed})
            # 反思：若不可行，直接返回可供对比的具体调整方案
            alternatives = []
            if not draft["feasible"]:
                if draft.get("required_weekly"):
                    alternatives.append({"option": "提高每周投入", "weekly_hours": draft["required_weekly"], "target_weeks": target_weeks})
                alternatives.append({"option": "顺延目标周期", "weekly_hours": weekly_hours, "target_weeks": draft["estimated_weeks"]})
            return {
                "direction": draft["direction_name"],
                "target_weeks": draft["target_weeks"],
                "weekly_hours": draft["weekly_hours"],
                "total_hours": draft["total_hours"],
                "estimated_weeks": draft["estimated_weeks"],
                "feasible": draft["feasible"],
                "verdict": draft["verdict"],
                "required_weekly": draft.get("required_weekly"),
                "min_feasible_weeks": draft.get("min_feasible_weeks"),
                "missing_skills": draft.get("missing_skills", [])[:6],
                "alternatives": alternatives,
                "first_3_courses": [r["course"] for r in draft.get("plan_rows", [])[:3]],
            }

        if name == "manage_goal_status":
            action = str(args.get("action", "review")).strip().lower()
            if not self.goal or self.goal.get("status") != "active":
                self.add_step("manage_goal_status", "管理当前学习目标", {"action": action}, "当前暂无进行中的目标", ok=False)
                return {"error": "当前没有进行中的学习目标，可以先调用 create_goal_draft 制定一个目标。"}

            if action == "review":
                rev = review_goal(self.goal, self.profile, self.progress, today=self.today)
                health = evaluate_goal_health(self.goal, self.profile, self.progress, today=self.today)
                self.add_step(
                    "manage_goal_status",
                    "复盘当前学习目标",
                    {"action": "review"},
                    f"状态：{rev['status']} · 完成 {rev['progress_pct']:.0f}% · 时间 {rev['time_pct']:.0f}% · 风险：{health['risk']}",
                )
                self._add_card({"type": "goal_review", "goal": self.goal, "review": rev})
                return {"review": rev, "health": health}

            if action == "replan":
                new_goal, replan_msg = replan_goal(self.goal, self.profile, today=self.today)
                self.goal = new_goal
                self.goal_changed = True
                rev = review_goal(self.goal, self.profile, self.progress, today=self.today)
                self.add_step("manage_goal_status", "重排剩余学习计划", {"action": "replan"}, replan_msg)
                self._add_card({"type": "goal_review", "goal": self.goal, "review": rev})
                return {"message": replan_msg, "new_weekly_hours": self.goal.get("weekly_hours"), "version": self.goal.get("version"), "review": rev}

            if action in ("complete", "abandon"):
                label = "请求确认完成目标" if action == "complete" else "请求确认放弃目标"
                self.add_step("manage_goal_status", label, {"action": action}, f"已生成确认卡片（{self.goal.get('direction_name', '')}）")
                self._add_card({"type": "goal_action_confirm", "action": action, "goal": self.goal})
                return {"requires_user_confirmation": True, "action": action, "goal_name": self.goal.get("direction_name", "")}

            return {"error": f"不支持的 action：{action}"}

        if name == "record_checkin":
            mins = max(1, min(600, int(args.get("minutes") or 30)))
            note = str(args.get("note") or "").strip()[:120]
            course = _resolve_course_by_name(args.get("course_name"))
            if course is None:
                focus = self._focus_direction()
                nxt = next_courses(self.profile, focus["id"], 1)
                course = nxt[0] if nxt else None
            if course is None:
                self.add_step("record_checkin", "记录学习打卡", args, "未找到可打卡课程", ok=False)
                return {"error": "未找到可打卡课程，请提供具体课程名。"}

            if self.checkin_fn is not None:
                self.progress = self.checkin_fn(course["id"], mins, note)
            else:
                self.progress.setdefault("checkins", []).append({
                    "date": (self.today or date.today()).isoformat(),
                    "time": "",
                    "course_id": course["id"],
                    "minutes": mins,
                    "note": note,
                })
            self.add_step("record_checkin", "记录学习打卡", {"course": course["name"], "minutes": mins}, f"《{course['name']}》 +{mins} 分钟")
            self._add_card({"type": "checkin_done", "course_id": course["id"], "course_name": course["name"], "minutes": mins})

            out = {"course": course["name"], "minutes": mins, "auto_review": None}
            if self.goal and self.goal.get("status") == "active":
                auto = auto_review_after_checkin(self.goal, self.profile, self.progress, today=self.today)
                self.goal = auto["goal"]
                self.goal_changed = True
                rev = auto["review"]
                self.add_step(
                    "auto_review_goal",
                    "打卡后自动复盘目标",
                    {"goal": self.goal.get("direction_name", "")},
                    f"状态：{rev['status']}（进度 {rev['progress_pct']:.0f}% / 时间 {rev['time_pct']:.0f}%）"
                    + (" · 已触发自动重排" if auto.get("replanned") else ""),
                )
                self._add_card({"type": "goal_review", "goal": self.goal, "review": rev})
                out["auto_review"] = {"message": auto["message"], "status": rev["status"], "replanned": auto["replanned"]}
            return out

        if name == "analyze_jd_gap":
            jd_text = str(args.get("jd_text") or "").strip()
            role_title = str(args.get("role_title") or "").strip()
            jd_skills = _extract_jd_skills(role_title + " " + jd_text)
            covered = get_covered_skills(self.profile)
            matched = [s for s in jd_skills if s in covered]
            missing = [s for s in jd_skills if s not in covered]
            match_pct = round(len(matched) / len(jd_skills) * 100, 1) if jd_skills else 0.0

            # 找最接近的内置就业方向
            recs = recommend_directions(self.profile)
            best_dir = _resolve_direction_by_name(role_title or jd_text[:60], recs)
            if best_dir is None and jd_skills:
                jd_set = set(jd_skills)
                best_dir = max(
                    recs,
                    key=lambda r: (len(set(r.get("core_skills", [])) & jd_set), r["total_score"]),
                )
            if best_dir is None:
                best_dir = recs[0]
            self.selected_direction_id = best_dir["id"]

            # 从 1600 门课程库匹配覆盖最多 JD 缺口技能的未学课程
            learned = set(self.profile.get("learned_courses", []))
            missing_set = set(missing) or set(best_dir.get("missing_skills", []))
            scored_courses = []
            for c in load_courses():
                if c["id"] in learned:
                    continue
                hit = len(set(c.get("skills", [])) & missing_set)
                in_dir = 1 if best_dir["id"] in c.get("directions", []) else 0
                if hit > 0:
                    scored_courses.append((-hit, -in_dir, c.get("stage", 9), c.get("hours", 99), c))
            scored_courses.sort(key=lambda x: x[:4])
            catchup = [x[-1] for x in scored_courses[:5]]
            if not catchup:
                catchup = next_courses(self.profile, best_dir["id"], 4)

            self.add_step(
                "analyze_jd_gap",
                "解析真实岗位 JD 与技能缺口",
                {"role_title": role_title or best_dir["name"]},
                f"识别 {len(jd_skills)} 项 JD 技能 · 匹配 {match_pct:.0f}% · 缺口 {len(missing)} 项 · 匹配 {len(catchup)} 门补课",
            )
            self._add_card({
                "type": "jd_gap",
                "role_title": role_title or best_dir["name"],
                "direction_id": best_dir["id"],
                "direction_name": best_dir["name"],
                "match_pct": match_pct,
                "matched_skills": matched,
                "missing_skills": missing,
                "courses": catchup[:4],
            })
            return {
                "closest_direction": best_dir["name"],
                "closest_direction_id": best_dir["id"],
                "jd_skills": jd_skills,
                "matched_skills": matched,
                "missing_skills": missing,
                "jd_match_pct": match_pct,
                "recommended_courses": [
                    {"id": c["id"], "name": c["name"], "hours": c.get("hours"), "skills": c.get("skills", [])}
                    for c in catchup
                ],
            }

        if name == "prepare_report_export":
            focus = self._focus_direction(args.get("direction_name"))
            self.add_step(
                "prepare_report_export",
                "准备个人规划报告导出",
                {"direction": focus["name"], "has_goal": bool(self.goal)},
                f"已就绪：{focus['name']} 完整规划报告（Word / PDF）",
            )
            self._add_card({"type": "export_report", "direction_id": focus["id"]})
            return {"ready": True, "direction": focus["name"], "formats": ["docx", "pdf"]}

        self.add_step(name, f"未知工具 {name}", args, "工具不存在", ok=False)
        return {"error": f"未知工具：{name}"}


def build_proactive_greeting(profile: dict, goal: dict | None, progress: dict, today: date | None = None) -> dict:
    """根据用户当前真实状态，生成主动式智能体开场白与上下文快捷指令。"""
    recs = recommend_directions(profile)
    top = recs[0] if recs else None
    if goal and goal.get("status") == "active":
        nudges = build_goal_nudges(goal, profile, progress, today=today)
        rev = review_goal(goal, profile, progress, today=today)
        next_name = rev["next_courses"][0] if rev.get("next_courses") else "下一门课"
        if nudges:
            lead = nudges[0]["message"]
            msg = (
                f"👋 你好，我是你的 **Career Compass 自主规划智能体**。\n\n"
                f"{lead}\n\n"
                f"当前进行中目标：**{goal.get('icon', '🎯')} {goal.get('direction_name', '')}**"
                f"（进度 {rev['progress_pct']:.0f}% · 第 {rev['current_week']}/{goal.get('target_weeks', 12)} 周）。"
                f"你可以让我复盘重排、打卡，或直接粘贴一段目标公司 JD 对齐技能缺口。"
            )
            suggestions = [
                "帮我复盘目标并重排计划",
                f"今天学了 30 分钟《{next_name}》帮我打卡",
                "在课程库里搜一下和实战项目相关的课",
                "导出我最新的学习规划报告",
            ]
        else:
            msg = (
                f"👋 欢迎回来！你的 **{goal.get('icon', '🎯')} {goal.get('direction_name', '')}** 目标正在推进中"
                f"（已完成 {rev['progress_pct']:.0f}% · 状态：{rev['status']}）。\n\n"
                f"下一步建议学习 **《{next_name}》**。你可以直接在这里打卡、改画像、贴真实 JD 测缺口或导出报告。"
            )
            suggestions = [
                f"今天学了 40 分钟《{next_name}》帮我打卡",
                "帮我复盘一下当前目标进度",
                f"详细介绍《{next_name}》这门课",
                "导出我的职业与学习规划报告",
            ]
        return {"message": msg, "suggestions": suggestions}

    if profile == DEFAULT_PROFILE:
        msg = (
            "👋 你好，我是 **Career Compass 自主规划智能体**。\n\n"
            "我配备了完整的职业规划工具链——你可以直接下达**多步复合指令**（增删改画像、对比多方向学完周数、全库搜课、制定/复盘/重排目标、打卡、导报告），"
            "也可以直接**粘贴一段招聘岗位 JD**，让我拆解技能缺口并排补课计划。"
        )
        suggestions = [
            "我是软件工程本科，会 Python 和 SQL，对比后端开发和数据分析哪个更容易在 12 周内学完，并帮我出计划",
            "帮我分析这段岗位 JD：招聘后端开发实习生，要求熟悉 Java、Spring Boot、SQL、Redis、Docker、Linux 和 Git",
            "在课程库里帮我搜一下跟 RAG 或大模型相关的课",
            "导出我的职业规划报告",
        ]
        return {"message": msg, "suggestions": suggestions}

    top_str = f"**{top['icon']} {top['name']}**（综合匹配 {top['total_score']:.1f}%）" if top else "匹配方向"
    msg = (
        f"👋 你好！按你目前的画像（{summary_line(profile)}），第一推荐方向是 {top_str}。\n\n"
        "目前还没有启动正式学习目标。你可以让我按这个方向排计划、对比两个方向哪个更快学完，或者粘贴一段真实岗位 JD 让我查缺补漏。"
    )
    suggestions = [
        f"帮我制定 12 周{top['name'] if top else ''}学习目标，每周 {profile.get('weekly_hours', 10)} 小时",
        "对比一下前两个推荐方向哪个更容易学完？",
        "帮我分析一段后端实习 JD：要求熟悉 Python、FastAPI、SQL、Docker、Linux",
        "导出我的职业规划报告",
    ]
    return {"message": msg, "suggestions": suggestions}


def _build_react_system_prompt(runtime: CopilotRuntime, memory_text: str | None, feedback_hint: str | None) -> str:
    goal_desc = "无"
    if runtime.goal and runtime.goal.get("status") == "active":
        goal_desc = (
            f"{runtime.goal.get('direction_name', '')}（{runtime.goal.get('target_weeks')}周，"
            f"每周{runtime.goal.get('weekly_hours')}h，第{runtime.goal.get('version', 1)}版）"
        )
    extras = []
    if memory_text:
        extras.append(f"用户长期偏好（请务必遵守）：{memory_text}")
    if feedback_hint:
        extras.append(f"历史负反馈改进要求（请避免再犯）：{feedback_hint}")
    extra_block = ("\n" + "\n".join(extras)) if extras else ""
    return (
        "你是 Career Compass 自主职业规划与学习智能体。请始终用清晰、具体、简洁的中文回答。\n"
        "核心行为准则：\n"
        "1. 凡是涉及查看/修改画像、方向排行/对比、搜课、查课程学习包、建计划、打卡、复盘/重排/完成/放弃目标、分析岗位 JD、导出报告，必须调用对应工具，绝不凭空编造分数、学时、周数或薪资。\n"
        "2. 遇到多步复合指令（如「先删掉某技能，再对比两个方向哪个更快学完，然后给更快的那个出计划」），请连续多轮调用工具，基于前一步真实返回值做决策。\n"
        "3. 若 create_goal_draft 返回 feasible=false，请在最终答复中清晰对比提高每周投入与顺延周期两种方案，并提示用户可直接点击下方卡片按钮启动。\n"
        "4. 若用户问题涉及薪资，明确告知 Career Compass 不提供薪资预测，建议结合目标城市真实招聘 JD 判断。\n"
        "5. 若用户的请求过于模糊且缺少关键方向信息，可简洁反问 1-2 个澄清问题。\n"
        f"当前画像：{summary_line(runtime.profile)}\n"
        f"当前技能：{', '.join(runtime.profile.get('skills', [])) or '暂无'}\n"
        f"当前进行中目标：{goal_desc}{extra_block}"
    )


def _run_glm_react_loop(
    question: str,
    runtime: CopilotRuntime,
    history: list[dict] | None,
    memory_text: str | None,
    feedback_hint: str | None,
    llm_caller: Callable[[list[dict], list[dict]], dict] | None = None,
) -> tuple[str | None, str | None]:
    """执行 GLM 原生 Function Calling ReAct 循环。返回 (final_answer, error_msg)。"""
    if llm_caller is None:
        if not get_glm_api_key():
            return None, None
        import requests

        def _default_caller(messages: list[dict], tools: list[dict]) -> dict:
            r = requests.post(
                _glm_endpoint(),
                headers={"Authorization": "Bearer " + str(get_glm_api_key())},
                json={
                    "model": get_glm_model(),
                    "messages": messages,
                    "tools": tools,
                    "tool_choice": "auto",
                    "temperature": 0.3,
                    "max_tokens": 1000,
                },
                timeout=(8, 35),
            )
            r.raise_for_status()
            return r.json()

        llm_caller = _default_caller

    messages: list[dict] = [{"role": "system", "content": _build_react_system_prompt(runtime, memory_text, feedback_hint)}]
    messages.extend(_recent_history(history, max_turns=MAX_CONTEXT_TURNS))
    messages.append({"role": "user", "content": question})

    try:
        for _ in range(MAX_REACT_STEPS):
            resp = llm_caller(messages, COPILOT_TOOL_SPECS)
            choices = resp.get("choices") or []
            if not choices:
                return None, "模型返回空结果"
            msg = choices[0].get("message") or {}
            tool_calls = msg.get("tool_calls") or []

            if tool_calls:
                messages.append({
                    "role": "assistant",
                    "content": msg.get("content") or "",
                    "tool_calls": tool_calls,
                })
                for tc in tool_calls:
                    fn = tc.get("function") or {}
                    tname = str(fn.get("name") or "").strip()
                    raw_args = fn.get("arguments") or "{}"
                    try:
                        parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                    except Exception:
                        parsed_args = {}
                    obs = runtime.execute_tool(tname, parsed_args)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.get("id") or f"call_{len(runtime.steps)}",
                        "name": tname,
                        "content": json.dumps(obs, ensure_ascii=False)[:2400],
                    })
                continue

            content = str(msg.get("content") or "").strip()
            if content:
                return content, None
            return None, "模型未返回文本内容"

        # 达到最大步数后，最后请模型基于已有工具观测做一次总结（不再传 tools）
        messages.append({"role": "user", "content": "请直接基于以上全部工具执行结果，给出简洁、具体的中文结论和下一步建议。"})
        resp = llm_caller(messages, [])
        content = str(((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        return (content or None), None
    except Exception as e:
        return None, str(e)[:200]


def _run_rule_turn(
    question: str,
    runtime: CopilotRuntime,
    history: list[dict] | None,
    memory_text: str | None,
    feedback_hint: str | None,
) -> str:
    """确定性规则工具链（无 GLM Key 或 Function Calling 异常时的完整兜底）。"""
    q = (question or "").strip()
    q_low = q.lower()
    recent = _recent_history(history)
    answer_parts: list[str] = []

    # 1. 处理自然语言删除技能/课程
    if _is_remove_skill_intent(q):
        rem_skills = [s for s in runtime.profile.get("skills", []) if _skill_in_text(s, q_low)]
        rem_courses = [c["id"] for c in load_courses() if c["id"] in set(runtime.profile.get("learned_courses", [])) and c["name"].lower() in q_low]
        if rem_skills or rem_courses:
            res_u = runtime.execute_tool("update_profile", {"remove_skills": rem_skills, "remove_courses": rem_courses})
            if res_u.get("changes"):
                answer_parts.append("✏️ 已更新你的画像：" + "；".join(res_u["changes"]))
    elif not (_is_checkin_intent(q) and not any(k in q for k in ("学完", "学过了", "已完成"))) and not _is_jd_text(q):
        newp, p_changes = _apply_profile_updates(q, runtime.profile)
        if p_changes:
            newly_learned = [cid for cid in newp.get("learned_courses", []) if cid not in set(runtime.profile.get("learned_courses", []))]
            runtime.profile = newp
            runtime.profile_changed = True
            runtime.changes.extend(p_changes)
            runtime.add_step("update_profile", "更新个人画像", {"changes": p_changes}, "；".join(p_changes))
            if newly_learned and runtime.complete_fn is not None:
                for cid in newly_learned:
                    runtime.progress = runtime.complete_fn(cid)
            answer_parts.append("✏️ 已同步更新你的画像：" + "；".join(p_changes))

    recs = recommend_directions(runtime.profile)
    focus = _resolve_focus_direction(q, recs, recent)
    if runtime.goal and not _find_direction_ids(q):
        grec = next((r for r in recs if r["id"] == runtime.goal.get("direction_id")), None)
        if grec:
            focus = grec
    if focus:
        runtime.selected_direction_id = focus["id"]

    handled = False

    # 2a. 真实岗位 JD 缺口分析
    if _is_jd_text(q):
        handled = True
        obs = runtime.execute_tool("analyze_jd_gap", {"jd_text": q})
        lines = [
            f"📋 **岗位 JD 技能缺口诊断**（最接近方向：**{obs['closest_direction']}**）：",
            f"- **JD 技能匹配率**：**{obs['jd_match_pct']:.0f}%**（识别到 {len(obs['jd_skills'])} 项要求技能）",
            f"- **✅ 已具备**：{'、'.join(obs['matched_skills']) or '暂无'}",
            f"- **📌 核心缺口**：{'、'.join(obs['missing_skills']) or '无明显缺口'}",
        ]
        if obs["recommended_courses"]:
            lines.append("- **🎯 优先补课建议**：" + "、".join(f"《{c['name']}》({c['hours']}h)" for c in obs["recommended_courses"][:4]))
        lines.append("\n你可以直接点击下方卡片一键标记已学，或按该 JD 方向启动冲刺目标。")
        answer_parts.append("\n".join(lines))

    # 2b. 导出报告
    if not handled and _is_export_intent(q_low):
        handled = True
        obs = runtime.execute_tool("prepare_report_export", {"direction_name": focus["name"] if focus else ""})
        answer_parts.append(f"📄 已准备好 **{obs['direction']}** 的规划报告（Word `.docx` / PDF `.pdf`），点击下方按钮直接下载。")

    # 2c. 目标完成 / 放弃（确认卡）
    lifecycle = _is_goal_lifecycle_intent(q)
    if not handled and lifecycle:
        handled = True
        obs = runtime.execute_tool("manage_goal_status", {"action": lifecycle})
        if obs.get("error"):
            answer_parts.append(obs["error"])
        else:
            verb = "完成" if lifecycle == "complete" else "放弃"
            answer_parts.append(f"为防止误操作，请点击下方卡片中的按钮确认**{verb}**当前目标「{obs['goal_name']}」。")

    # 2d. 打卡工具
    if not handled and _is_checkin_intent(q):
        handled = True
        mins = _extract_minutes(q)
        course = _find_course(q)
        obs = runtime.execute_tool("record_checkin", {"course_name": course["name"] if course else "", "minutes": mins, "note": q[:80]})
        if obs.get("error"):
            answer_parts.append(obs["error"])
        else:
            answer_parts.append(f"✅ 已为你打卡：**《{obs['course']}》 +{obs['minutes']} 分钟**（只记录时长，不会自动标已学）。")
            if obs.get("auto_review"):
                answer_parts.append(obs["auto_review"]["message"])

    # 2e. 复盘 / 重排
    if not handled and (_is_replan_intent(q) or _is_review_intent(q)):
        if runtime.goal and runtime.goal.get("status") == "active":
            handled = True
            act = "replan" if _is_replan_intent(q) else "review"
            obs = runtime.execute_tool("manage_goal_status", {"action": act})
            if act == "replan":
                answer_parts.append(obs["message"])
            else:
                rev = obs["review"]
                health = obs["health"]
                answer_parts.append(
                    f"📊 **{runtime.goal.get('direction_name', '')} 目标复盘**：状态 **{rev['status']}**"
                    f"（完成 {rev['progress_pct']:.0f}% / 时间进度 {rev['time_pct']:.0f}% · 风险 {health['risk']}）。\n\n{rev['advice']}"
                )

    # 2f. 对比 + 顺带出计划（支持常见复合句）
    dir_ids = _find_direction_ids(q)
    if not handled and len(dir_ids) >= 2 and any(k in q for k in ("哪个", "对比", "比较", "还是")):
        handled = True
        by_id = {r["id"]: r for r in recs}
        d_names = [by_id[d]["name"] for d in dir_ids[:3] if d in by_id]
        obs = runtime.execute_tool("compare_directions", {"direction_names": d_names})
        lines = ["我们从四维匹配度和预计学完周期对比这几个方向："]
        for d in obs["compared"]:
            lines.append(
                f"- **{d['name']}**：综合 {d['total_score']:.1f}% ｜ 待学 {d['pending_hours']}h（按每周 {d['weekly_hours_basis']}h 约 **{d['estimated_weeks']} 周**）｜ 缺口：{'、'.join(d['missing_skills'][:4]) or '无'}"
            )
        easiest = min(obs["compared"], key=lambda x: (x["estimated_weeks"], -x["total_score"]))
        best_match = max(obs["compared"], key=lambda x: x["total_score"])
        lines.append(f"从**最快学完**看，**{easiest['name']}**（约 {easiest['estimated_weeks']} 周）更容易上手；从**综合匹配度**看，**{best_match['name']}**（{best_match['total_score']:.1f}%）更高。")
        answer_parts.append("\n".join(lines))
        if _is_goal_create_intent(q):
            parsed = parse_goal_text(q, runtime.profile)
            pick_name = easiest["name"] if any(k in q for k in ("容易", "快", "短")) else best_match["name"]
            g_obs = runtime.execute_tool(
                "create_goal_draft",
                {"direction_name": pick_name, "target_weeks": parsed["target_weeks"], "weekly_hours": parsed["weekly_hours"], "goal_text": q},
            )
            answer_parts.append(f"🎯 已按 **{g_obs['direction']}** 生成计划草稿：{g_obs['verdict']} 点击下方卡片即可一键启动。")

    # 2g. 新建目标草稿
    if not handled and _is_goal_create_intent(q):
        handled = True
        parsed = parse_goal_text(q, runtime.profile)
        obs = runtime.execute_tool(
            "create_goal_draft",
            {
                "direction_name": parsed["direction_name"],
                "target_weeks": parsed["target_weeks"],
                "weekly_hours": parsed["weekly_hours"],
                "goal_text": q,
            },
        )
        lines = [
            f"🎯 已为你生成 **{obs['direction']}** 的学习目标方案：",
            f"- **目标周期**：{obs['target_weeks']} 周 · **每周投入**：{obs['weekly_hours']} 小时 · **待学**：{obs['total_hours']} 学时（预计 {obs['estimated_weeks']} 周）",
            f"- **可行性诊断**：{obs['verdict']}",
        ]
        if obs.get("alternatives"):
            alt_txt = "；".join(
                f"{a['option']}（每周 {a['weekly_hours']}h / {a['target_weeks']} 周）" for a in obs["alternatives"]
            )
            lines.append(f"- **调整方案对比**：{alt_txt}")
        lines.append("\n直接在下方卡片点击 **「✅ 采纳并启动这个目标」** 或调整按钮即可生效。")
        answer_parts.append("\n".join(lines))

    # 2h. 全库搜课
    if not handled and _is_catalog_search_intent(q):
        handled = True
        kw = re.sub(r".*(?:搜一下|搜索|查一下|有没有|跟|和|关于)", "", q)
        kw = re.sub(r"(?:相关的?课程?|的课程?|课程|学习包|吗|？|\?|呢|吧).*", "", kw).strip()
        obs = runtime.execute_tool("search_course_catalog", {"keyword": kw or q[:12], "limit": 6})
        if obs["courses"]:
            lines = [f"📚 在 1600 门课程库中为你找到 {obs['total_matched']} 门相关课程，优先推荐："]
            for i, c in enumerate(obs["courses"], 1):
                pack_tag = " · 📖含完整学习包" if c["has_learning_pack"] else ""
                lines.append(f"{i}. **《{c['name']}》**（{c['hours']}h · {c['level']}{pack_tag}）— {c['summary']}")
            answer_parts.append("\n".join(lines))
        else:
            answer_parts.append(f"在 1600 门课程库中暂未搜到包含「{kw or q}」的课程，可以换个更通用的技术关键词试试。")

    # 2i. 课程详解 / 下一步课程 / 推荐 / 通用问答
    if not handled:
        course = _find_course(q)
        if course is not None and any(k in q for k in ("课", "详细", "介绍", "讲什么", "知识点", "怎么学")):
            obs = runtime.execute_tool("get_course_detail", {"course_name": course["name"]})
            answer_parts.append(obs["detail_markdown"])
        elif any(k in q for k in ("先学", "从哪", "第一门", "怎么开始", "学什么", "学哪")):
            obs = runtime.execute_tool("next_recommended_courses", {"direction_name": focus["name"], "limit": 4})
            res = answer_question(q, runtime.profile, use_llm=False, history=recent)
            ans_body = res["answer"].split("\n\n", 1)[-1] if res["answer"].startswith("✏️ 已更新你的画像：") else res["answer"]
            answer_parts.append(ans_body)
        elif any(k in q for k in ("适合", "能不能", "匹配", "推荐什么", "推荐哪个")):
            runtime.execute_tool("recommend_directions", {"limit": 5})
            res = answer_question(q, runtime.profile, use_llm=False, history=recent)
            ans_body = res["answer"].split("\n\n", 1)[-1] if res["answer"].startswith("✏️ 已更新你的画像：") else res["answer"]
            answer_parts.append(ans_body)
        else:
            runtime.add_step(
                "analyze_profile_context",
                "结合画像与知识库生成建议",
                {"focus_direction": focus["name"] if focus else ""},
                f"当前聚焦：{focus['name']}（{focus['total_score']:.1f}%）" if focus else "已加载画像",
            )
            res = answer_question(q, runtime.profile, use_llm=False, history=recent)
            ans_body = res["answer"].split("\n\n", 1)[-1] if res["answer"].startswith("✏️ 已更新你的画像：") else res["answer"]
            answer_parts.append(ans_body)

    local_answer = "\n\n".join(p for p in answer_parts if p).strip()
    if memory_text:
        local_answer = local_answer.rstrip() + f"\n\n🧠 长期记忆：已参考你的偏好——{memory_text}"
    if feedback_hint:
        local_answer = local_answer.rstrip() + f"\n\n🛠 已按此前反馈改进：{feedback_hint}"
    return local_answer


def run_copilot_turn(
    question: str,
    profile: dict,
    goal: dict | None = None,
    progress: dict | None = None,
    selected_direction_id: str | None = None,
    history: list[dict] | None = None,
    memory_text: str | None = None,
    feedback_hint: str | None = None,
    checkin_fn: Callable[[str, int, str], dict] | None = None,
    complete_fn: Callable[[str], dict] | None = None,
    today: date | None = None,
    use_llm: bool = False,
    llm_caller: Callable[[list[dict], list[dict]], dict] | None = None,
    on_step: Callable[[dict], None] | None = None,
) -> dict:
    """执行一轮自主规划智能体对话。

    - 当 `use_llm=True` 且（配置了 GLM Key 或传入了 `llm_caller`）时，优先走原生 Function Calling ReAct 多步循环；
    - 否则或 ReAct 失败时无缝降级到确定性规则工具链，保证零崩溃、可审计。
    """
    runtime = CopilotRuntime(
        profile=profile,
        goal=goal,
        progress=progress,
        selected_direction_id=selected_direction_id,
        checkin_fn=checkin_fn,
        complete_fn=complete_fn,
        today=today,
        on_step=on_step,
    )

    decision_source = "rule"
    llm_error = None
    answer_text = ""

    if use_llm and (llm_caller is not None or get_glm_api_key()):
        react_ans, react_err = _run_glm_react_loop(
            question,
            runtime,
            history=history,
            memory_text=memory_text,
            feedback_hint=feedback_hint,
            llm_caller=llm_caller,
        )
        if react_ans:
            answer_text = react_ans
            decision_source = "glm_react"
        else:
            llm_error = react_err

    if not answer_text:
        answer_text = _run_rule_turn(
            question,
            runtime,
            history=history,
            memory_text=memory_text,
            feedback_hint=feedback_hint,
        )
        decision_source = "rule"

    return {
        "answer": answer_text,
        "steps": runtime.steps,
        "cards": runtime.cards,
        "profile": runtime.profile,
        "profile_changed": runtime.profile_changed,
        "goal": runtime.goal,
        "goal_changed": runtime.goal_changed,
        "progress": runtime.progress,
        "selected_direction_id": runtime.selected_direction_id,
        "changes": runtime.changes,
        "decision_source": decision_source,
        "llm_error": llm_error,
    }


def stream_copilot_reply(
    question: str,
    profile: dict,
    local_answer: str,
    steps: list[dict],
    history: list[dict] | None = None,
    memory_text: str | None = None,
    feedback_hint: str | None = None,
):
    """规则降级时的可选流式润色通道。"""
    step_lines = [f"- [{s['tool']}] {s['label']}：{s['summary']}" for s in steps]
    grounded_context = (
        "本轮工具真实执行结果（严禁编造或篡改其中的分数、学时、周数和课程名）：\n"
        + "\n".join(step_lines)
        + "\n\n整理后的核心答复：\n"
        + local_answer
    )
    return stream_glm_answer(
        question,
        profile,
        grounded_context,
        history=history,
        memory_text=memory_text,
        feedback_hint=feedback_hint,
    )
