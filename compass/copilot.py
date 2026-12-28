# -*- coding: utf-8 -*-
"""Career Compass 统一智能体内核：整合问答、画像更新、目标规划、打卡、复盘重排与报告导出。

设计原则：
1. 纯 Python 实现，不强依赖 Streamlit，便于单元测试与审计。
2. 每次对话输出可审计的 tool `steps`（供前端 `st.status` 展示思考与工具调用过程）、
   `cards`（供前端在对话气泡内直接渲染可交互卡片）以及状态变更 `state_updates`。
3. 没配 GLM API Key 时由确定性工具链 + 知识库完整驱动；配了 Key 时由 GLM 基于真实工具观测流式润色。
"""
from __future__ import annotations

import copy
import re
from datetime import date
from typing import Callable

from .advisor import (
    _apply_profile_updates,
    _course_detail_answer,
    _find_course,
    _find_direction_ids,
    _recent_history,
    _resolve_focus_direction,
    answer_question,
    stream_glm_answer,
)
from .agent_loop import build_goal_nudges, evaluate_goal_health, parse_goal_text
from .data import course_by_id, direction_by_id
from .engine import build_learning_plan, match_level, next_courses, recommend_directions, summary_line
from .goal_agent import auto_review_after_checkin, build_goal_plan, replan_goal, review_goal
from .state import DEFAULT_PROFILE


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
                f"👋 你好，我是你的 Career Compass 规划智能体。\n\n"
                f"{lead}\n\n"
                f"当前进行中目标：**{goal.get('icon', '🎯')} {goal.get('direction_name', '')}**"
                f"（进度 {rev['progress_pct']:.0f}% · 第 {rev['current_week']}/{goal.get('target_weeks', 12)} 周）。"
                f"你可以直接对我说「帮我重排计划」或「今天学了 30 分钟《{next_name}》帮我打卡」。"
            )
            suggestions = [
                "帮我复盘目标并重排计划",
                f"今天学了 30 分钟《{next_name}》帮我打卡",
                "这周先学哪门课？",
                "导出我最新的学习规划报告",
            ]
        else:
            msg = (
                f"👋 欢迎回来！你的 **{goal.get('icon', '🎯')} {goal.get('direction_name', '')}** 目标正在推进中"
                f"（已完成 {rev['progress_pct']:.0f}% · 状态：{rev['status']}）。\n\n"
                f"下一步建议学习 **《{next_name}》**。直接告诉我你的学习时长就能打卡，或让我帮你复盘、查课、导出报告。"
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
            "👋 你好，我是 **Career Compass 规划智能体**。\n\n"
            "你不用来回切换页面——直接在这里说一句话，我可以自主帮你 **更新个人画像、测算 300 个就业方向、制定周目标、记录打卡、复盘重排和导出 Word/PDF 报告**。\n\n"
            "试试直接告诉我你的 **学历、专业、会哪些技能、想去什么方向**，或者点下方快捷指令体验："
        )
        suggestions = [
            "我是软件工程本科，会 Python 和 SQL，想 12 周冲后端实习，每周 15 小时",
            "后端开发和大模型应用开发哪个更适合我？",
            "我该先学什么？",
            "导出我的职业规划报告",
        ]
        return {"message": msg, "suggestions": suggestions}

    top_str = f"**{top['icon']} {top['name']}**（综合匹配 {top['total_score']:.1f}%）" if top else "匹配方向"
    msg = (
        f"👋 你好！按你目前的画像（{summary_line(profile)}），第一推荐方向是 {top_str}。\n\n"
        "目前还没有启动正式学习目标。你可以让我直接按这个方向排一份可执行周计划，或对比几个备选方向。"
    )
    suggestions = [
        f"帮我制定 12 周{top['name'] if top else ''}学习目标，每周 {profile.get('weekly_hours', 10)} 小时",
        "我还缺哪些核心技能？",
        "我该先学什么？",
        "导出我的职业规划报告",
    ]
    return {"message": msg, "suggestions": suggestions}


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
) -> dict:
    """执行一轮统一智能体对话：意图路由 → 多工具执行 → 产出思考轨迹、交互卡片与回答草稿。

    返回：
      {
        "answer": str,                # 基于工具观测的本地完整回答（也可交给 GLM 润色）
        "steps": list[dict],          # 可审计工具调用步骤（用于 st.status 展示）
        "cards": list[dict],          # 对话内交互卡片（方向/计划草稿/打卡/复盘/报告导出）
        "profile": dict,              # 可能被更新后的画像
        "profile_changed": bool,
        "goal": dict | None,          # 可能被自动复盘/重排更新后的目标
        "goal_changed": bool,
        "progress": dict,             # 可能被打卡/标已学更新后的进度
        "selected_direction_id": str | None,
        "changes": list[str],         # 画像或状态变更摘要
      }
    """
    q = (question or "").strip()
    q_low = q.lower()
    cur_profile = copy.deepcopy(profile)
    cur_goal = copy.deepcopy(goal) if goal else None
    cur_progress = copy.deepcopy(progress) if progress is not None else {"checkins": [], "completed_courses": []}
    steps: list[dict] = []
    cards: list[dict] = []
    changes: list[str] = []
    profile_changed = False
    goal_changed = False
    focus_dir_id = selected_direction_id

    def _add_step(tool: str, label: str, args: dict, summary: str, ok: bool = True) -> None:
        steps.append({
            "step": len(steps) + 1,
            "tool": tool,
            "label": label,
            "arguments": args,
            "summary": summary,
            "ok": ok,
        })

    # 1. 始终先读取画像 & 识别自然语言里的画像更新（但把“打卡”与“学完”区分开）
    if _is_checkin_intent(q) and not any(k in q for k in ("学完", "学过了", "已完成")):
        newp, p_changes = cur_profile, []
    else:
        newp, p_changes = _apply_profile_updates(q, cur_profile)
    if p_changes:
        newly_learned = [cid for cid in newp.get("learned_courses", []) if cid not in set(cur_profile.get("learned_courses", []))]
        cur_profile = newp
        profile_changed = True
        changes.extend(p_changes)
        _add_step("update_profile", "更新个人画像", {"changes": p_changes}, "；".join(p_changes))
        if newly_learned and complete_fn is not None:
            for cid in newly_learned:
                cur_progress = complete_fn(cid)
            _add_step("mark_course_completed", "同步已完成课程", {"courses": newly_learned}, f"已同步 {len(newly_learned)} 门课到完成记录")

    recs = recommend_directions(cur_profile)
    recent = _recent_history(history)
    focus = _resolve_focus_direction(q, recs, recent)
    if cur_goal and not _find_direction_ids(q):
        goal_rec = next((r for r in recs if r["id"] == cur_goal.get("direction_id")), None)
        if goal_rec:
            focus = goal_rec
    if focus:
        focus_dir_id = focus["id"]

    answer_parts: list[str] = []
    if p_changes:
        answer_parts.append("✏️ 已同步更新你的画像：" + "；".join(p_changes))

    # 2. 按意图调度专项工具（可多工具串联）
    handled_primary = False

    # 2a. 导出报告
    if _is_export_intent(q_low):
        handled_primary = True
        _add_step(
            "prepare_report_export",
            "准备个人规划报告导出",
            {"direction_id": focus["id"] if focus else "", "has_goal": bool(cur_goal)},
            f"已就绪：完整职业报告 & 当前学习计划（Word / PDF）",
        )
        cards.append({"type": "export_report", "direction_id": focus["id"] if focus else ""})
        answer_parts.append(
            f"📄 已为你准备好基于当前画像与 **{focus['name']}** 的规划报告（含 Word `.docx` 与 PDF `.pdf`）。"
            "直接点击下方按钮即可下载。"
        )

    # 2b. 打卡工具（可串联自动复盘/重排）
    if _is_checkin_intent(q):
        handled_primary = True
        mins = _extract_minutes(q)
        course = _find_course(q)
        if course is None:
            nxt = next_courses(cur_profile, focus["id"], 1) if focus else []
            course = nxt[0] if nxt else None
        if course:
            if checkin_fn is not None:
                cur_progress = checkin_fn(course["id"], mins, q[:80])
            else:
                cur_progress.setdefault("checkins", []).append({
                    "date": (today or date.today()).isoformat(),
                    "time": "",
                    "course_id": course["id"],
                    "minutes": mins,
                    "note": q[:80],
                })
            _add_step(
                "record_checkin",
                "记录学习打卡",
                {"course": course["name"], "minutes": mins},
                f"《{course['name']}》 +{mins} 分钟",
            )
            cards.append({"type": "checkin_done", "course_id": course["id"], "course_name": course["name"], "minutes": mins})
            answer_parts.append(f"✅ 已为你打卡：**《{course['name']}》 +{mins} 分钟**（只记录学习时长，不会自动标记已学完）。")
            if cur_goal and cur_goal.get("status") == "active":
                auto = auto_review_after_checkin(cur_goal, cur_profile, cur_progress, today=today)
                cur_goal = auto["goal"]
                goal_changed = True
                rev = auto["review"]
                _add_step(
                    "auto_review_goal",
                    "自动复盘目标进度",
                    {"goal": cur_goal.get("direction_name", "")},
                    f"状态：{rev['status']}（进度 {rev['progress_pct']:.0f}% / 时间 {rev['time_pct']:.0f}%）"
                    + (" · 已触发自动重排" if auto.get("replanned") else ""),
                )
                answer_parts.append(auto["message"])
                cards.append({"type": "goal_review", "goal": cur_goal, "review": rev})
        else:
            _add_step("record_checkin", "记录学习打卡", {}, "未找到可打卡课程", ok=False)
            answer_parts.append("没有找到对应的待学课程，你可以指定一门课程名（例如「今天学了 30 分钟《Python 程序设计》帮我打卡」）。")

    # 2c. 复盘 / 重排现有目标
    if (_is_replan_intent(q) or _is_review_intent(q)) and not _is_checkin_intent(q):
        if cur_goal and cur_goal.get("status") == "active":
            handled_primary = True
            rev = review_goal(cur_goal, cur_profile, cur_progress, today=today)
            health = evaluate_goal_health(cur_goal, cur_profile, cur_progress, today=today)
            _add_step(
                "review_goal",
                "复盘当前学习目标",
                {"direction": cur_goal.get("direction_name", "")},
                f"状态：{rev['status']} · 完成 {rev['progress_pct']:.0f}% · 时间进度 {rev['time_pct']:.0f}% · 风险：{health['risk']}",
            )
            if _is_replan_intent(q):
                new_goal, replan_msg = replan_goal(cur_goal, cur_profile, today=today)
                cur_goal = new_goal
                goal_changed = True
                rev = review_goal(cur_goal, cur_profile, cur_progress, today=today)
                _add_step(
                    "replan_goal",
                    "重排剩余周计划",
                    {"weekly_hours": cur_goal.get("weekly_hours")},
                    replan_msg,
                )
                answer_parts.append(replan_msg)
            else:
                answer_parts.append(
                    f"📊 **{cur_goal.get('direction_name', '')} 目标复盘**：当前状态 **{rev['status']}**"
                    f"（完成进度 {rev['progress_pct']:.0f}% / 时间进度 {rev['time_pct']:.0f}% · 风险 {health['risk']}）。\n\n"
                    f"{rev['advice']}"
                )
            cards.append({"type": "goal_review", "goal": cur_goal, "review": rev})
        elif _is_replan_intent(q):
            # 没有进行中目标却说“帮我规划/重排”，转到新建目标草稿
            pass

    # 2d. 制定新目标计划（生成草稿 + 交互确认卡）
    if not handled_primary and _is_goal_create_intent(q):
        handled_primary = True
        parsed = parse_goal_text(q, cur_profile)
        _add_step(
            "parse_goal",
            "解析学习目标",
            {"goal_text": q[:60]},
            parsed["interpretation"] + f"（置信度：{parsed['confidence']}）",
        )
        draft = build_goal_plan(
            cur_profile,
            parsed["direction_id"],
            parsed["target_weeks"],
            parsed["weekly_hours"],
            goal_text=q,
        )
        focus_dir_id = draft["direction_id"]
        _add_step(
            "build_learning_plan",
            "生成分阶段周计划与可行性诊断",
            {"direction_id": draft["direction_id"], "target_weeks": draft["target_weeks"], "weekly_hours": draft["weekly_hours"]},
            f"{draft['direction_name']} · 待学 {draft['total_hours']}h · 预计 {draft['estimated_weeks']} 周 · {'可行' if draft['feasible'] else '偏紧'}",
        )
        cards.append({"type": "goal_draft", "draft": draft, "parsed": parsed})
        lines = [
            f"🎯 已为你生成 **{draft['icon']} {draft['direction_name']}** 的目标学习方案：",
            f"- **目标周期**：{draft['target_weeks']} 周 · **每周投入**：{draft['weekly_hours']} 小时 · **待学**：{draft['total_hours']} 学时（预计 {draft['estimated_weeks']} 周）",
            f"- **可行性诊断**：{draft['verdict']}",
        ]
        if draft.get("missing_skills"):
            lines.append(f"- **核心技能缺口**：{'、'.join(draft['missing_skills'][:6])}")
        lines.append("\n你可以直接在下方卡片中点击 **「✅ 采纳并启动这个目标」**，或一键按建议节奏调整。")
        answer_parts.append("\n".join(lines))

    # 2e. 课程详解 / 多方向对比 / 推荐 / 通用问答
    if not handled_primary:
        dir_ids = _find_direction_ids(q)
        course = _find_course(q)
        if course is not None and any(k in q for k in ("课", "详细", "介绍", "讲什么", "知识点", "怎么学")):
            _add_step("get_course_detail", "检索课程学习包", {"course_id": course["id"]}, f"命中《{course['name']}》")
            answer_parts.append(_course_detail_answer(course))
            cards.append({"type": "course_card", "course_id": course["id"]})
        elif len(dir_ids) >= 2 and any(k in q for k in ("哪个", "对比", "比较", "还是")):
            by_id = {r["id"]: r for r in recs}
            compared = [by_id[d] for d in dir_ids[:3] if d in by_id]
            _add_step(
                "compare_directions",
                "四维模型多方向对比",
                {"directions": [r["name"] for r in compared]},
                " vs ".join(f"{r['name']}({r['total_score']:.0f}%)" for r in compared),
            )
            res = answer_question(q, cur_profile, use_llm=False, history=recent)
            answer_parts.append(res["answer"])
            cards.append({"type": "directions_list", "title": "方向对比结果", "items": compared})
        elif any(k in q for k in ("先学", "从哪", "第一门", "怎么开始", "学什么", "学哪", "课程")):
            nxt = next_courses(cur_profile, focus["id"], 4)
            _add_step(
                "search_courses",
                "按先修与技能缺口检索下一步课程",
                {"direction": focus["name"]},
                f"推荐 {len(nxt)} 门优先课程：" + ("、".join(c["name"] for c in nxt[:3]) or "全部已学"),
            )
            res = answer_question(q, cur_profile, use_llm=False, history=recent)
            answer_parts.append(res["answer"])
            if nxt:
                cards.append({"type": "next_courses", "direction_id": focus["id"], "courses": nxt})
        elif any(k in q for k in ("适合", "能不能", "匹配", "推荐什么", "推荐哪个")):
            _add_step(
                "recommend_directions",
                "四维匹配度全量排序（300 个方向）",
                {"profile": summary_line(cur_profile)},
                "Top 3：" + "、".join(f"{r['name']}({r['total_score']:.0f}%)" for r in recs[:3]),
            )
            res = answer_question(q, cur_profile, use_llm=False, history=recent)
            answer_parts.append(res["answer"])
            cards.append({"type": "directions_list", "title": "为你推荐 Top 3 方向", "items": recs[:3]})
        else:
            _add_step(
                "analyze_profile_context",
                "结合画像与知识库生成建议",
                {"focus_direction": focus["name"] if focus else ""},
                f"当前聚焦：{focus['name']}（{focus['total_score']:.1f}%）" if focus else "已加载画像",
            )
            res = answer_question(q, cur_profile, use_llm=False, history=recent)
            # 去掉重复的「已更新画像」前缀（上面已统一拼装）
            ans_body = res["answer"]
            if p_changes and ans_body.startswith("✏️ 已更新你的画像："):
                ans_body = ans_body.split("\n\n", 1)[-1]
            answer_parts.append(ans_body)

    local_answer = "\n\n".join(p for p in answer_parts if p).strip()
    if memory_text:
        local_answer = local_answer.rstrip() + f"\n\n🧠 长期记忆：已参考你的偏好——{memory_text}"
    if feedback_hint:
        local_answer = local_answer.rstrip() + f"\n\n🛠 已按此前反馈改进：{feedback_hint}"

    return {
        "answer": local_answer,
        "steps": steps,
        "cards": cards,
        "profile": cur_profile,
        "profile_changed": profile_changed,
        "goal": cur_goal,
        "goal_changed": goal_changed,
        "progress": cur_progress,
        "selected_direction_id": focus_dir_id,
        "changes": changes,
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
    """把真实工具观测结果注入参考上下文，流式输出自然中文回答。"""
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
