# -*- coding: utf-8 -*-
"""AI 自主规划智能体工作台：左侧多步对话流 + 右侧动态交付物画布（Artifacts）。"""
from __future__ import annotations

import html
import queue
import threading
import uuid
from datetime import date, datetime, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.agent_loop import evaluate_plan, save_agent_run
from compass.auth import logout
from compass.copilot import build_proactive_greeting, run_copilot_turn, stream_copilot_reply
from compass.data import all_skill_names, course_by_id
from compass.database import (
    append_advisor_messages,
    clear_advisor_messages,
    clear_goal_record,
    get_glm_api_key,
    is_database_configured,
    list_advisor_conversations,
    load_advisor_feedback,
    load_advisor_messages,
    load_goal_record,
    load_interview_state_db,
    save_advisor_feedback,
    save_goal_record,
    save_interview_state_db,
)
from compass.engine import match_level, profile_completeness, recommend_directions, summary_line
from compass.feedback import build_feedback_guidance
from compass.goal_agent import build_goal_plan, replan_goal, review_goal, start_goal
from compass.knowledge_base import add_kb_document, process_chat_attachments
from compass.progress import get_stats, load_progress, record_checkin, record_completion
from compass.report import generate_report
from compass.report_export import build_docx_report, build_pdf_report
from compass.state import get_profile, get_selected_direction, save_profile, set_selected_direction
from compass.ui import page_setup, sidebar_profile
from compass.user_memory import get_user_memories, memory_text, remember_preferences

page_setup("AI 智能体工作台", "🧭")
sidebar_profile(show_profile_card=False)

user_id = st.session_state.get("cc_user_id")
is_logged_in = bool(user_id)
can_persist = bool(user_id and is_database_configured())
_cache_uid = str(user_id) if can_persist else None
profile = get_profile()

if "goal_agent" not in st.session_state:
    st.session_state["goal_agent"] = None
    if can_persist:
        try:
            st.session_state["goal_agent"] = load_goal_record(str(user_id))
        except Exception:
            st.session_state["goal_agent"] = None

if "advisor_interview" not in st.session_state and can_persist:
    try:
        _saved_iv = load_interview_state_db(str(user_id))
        if _saved_iv and _saved_iv.get("active"):
            st.session_state["advisor_interview"] = _saved_iv
            st.session_state.setdefault("advisor_artifact", {
                "type": "mock_interview",
                "title": f"1v1 模拟面试 · {_saved_iv.get('direction_name', '')}（断点续跑）",
                "state": _saved_iv,
            })
    except Exception:
        pass

goal = st.session_state.get("goal_agent")


def _get_progress_cached() -> dict:
    cached = st.session_state.get("cc_ws_progress_cache")
    if cached is not None and cached.get("uid") == _cache_uid:
        return cached["data"]
    data = load_progress()
    st.session_state["cc_ws_progress_cache"] = {"uid": _cache_uid, "data": data}
    return data


def _get_memories_cached() -> list[dict]:
    cached = st.session_state.get("cc_ws_mem_cache")
    if cached is not None and cached.get("uid") == _cache_uid:
        return cached["items"]
    items = get_user_memories(_cache_uid)
    st.session_state["cc_ws_mem_cache"] = {"uid": _cache_uid, "items": items}
    return items


@st.cache_data(show_spinner=False, max_entries=16)
def _cached_recommend_directions(prof: dict) -> list[dict]:
    return recommend_directions(prof)


progress = _get_progress_cached()


def _save_goal_state(new_goal: dict | None) -> None:
    st.session_state["goal_agent"] = new_goal
    if can_persist:
        try:
            if new_goal is not None:
                save_goal_record(str(user_id), new_goal)
            else:
                clear_goal_record(str(user_id))
        except Exception:
            pass


def _new_advisor_conversation_id() -> str:
    return f"conv-{uuid.uuid4().hex[:12]}"


def _guest_threads() -> list[dict]:
    return st.session_state.setdefault("advisor_guest_conversations", [])


def _advisor_conversations() -> list[dict]:
    if can_persist:
        cached = st.session_state.get("cc_ws_convs_cache")
        if cached is not None and cached.get("uid") == str(user_id):
            return cached["items"]
        try:
            items = list_advisor_conversations(str(user_id))
        except Exception:
            items = []
        st.session_state["cc_ws_convs_cache"] = {"uid": str(user_id), "items": items}
        return items
    return sorted(
        [{"id": c["id"], "title": c["title"], "count": len(c.get("messages", [])), "updated_at": c.get("updated_at", "")}
         for c in _guest_threads()],
        key=lambda x: x["updated_at"],
        reverse=True,
    )


def _invalidate_convs_cache() -> None:
    st.session_state.pop("cc_ws_convs_cache", None)


def _upsert_convs_cache(conv_id: str, first_text: str) -> None:
    """发完消息后直接更新本地会话列表缓存，避免触发 rerun 后再多打一次远程 DB。"""
    if not can_persist:
        return
    cached = st.session_state.get("cc_ws_convs_cache")
    if not isinstance(cached, dict) or cached.get("uid") != str(user_id):
        return
    now_str = datetime.now().strftime("%m-%d %H:%M")
    items = list(cached.get("items") or [])
    for idx, c in enumerate(items):
        if c.get("id") == conv_id:
            updated = dict(c)
            updated["count"] = int(updated.get("count", 0)) + 2
            updated["updated_at"] = now_str
            items.pop(idx)
            items.insert(0, updated)
            cached["items"] = items
            return
    items.insert(0, {
        "id": conv_id,
        "title": first_text.strip().replace("\n", " ")[:28] or "未命名对话",
        "count": 2,
        "updated_at": now_str,
    })
    cached["items"] = items


def _load_advisor_conversation(conversation_id: str) -> list[dict]:
    if can_persist:
        try:
            return load_advisor_messages(str(user_id), 200, conversation_id=conversation_id)
        except Exception:
            return []
    for c in _guest_threads():
        if c["id"] == conversation_id:
            return list(c.get("messages", []))
    return []


def _make_welcome(prof: dict, cur_goal: dict | None, prog: dict) -> tuple[dict, list[str]]:
    sig = (
        prof.get("education", ""),
        prof.get("major_id", ""),
        tuple(sorted(prof.get("skills", []))),
        tuple(sorted(prof.get("learned_courses", []))),
        int(prof.get("weekly_hours", 10) or 10),
        cur_goal.get("direction_id") if isinstance(cur_goal, dict) else None,
        cur_goal.get("version") if isinstance(cur_goal, dict) else None,
        cur_goal.get("status") if isinstance(cur_goal, dict) else None,
        len(prog.get("checkins", [])) if isinstance(prog, dict) else 0,
        len(prog.get("completed_courses", [])) if isinstance(prog, dict) else 0,
    )
    cached = st.session_state.get("cc_ws_welcome_cache")
    if cached is not None and cached.get("sig") == sig:
        return cached["msg"], cached["suggestions"]
    g = build_proactive_greeting(prof, cur_goal, prog)
    msg = {"role": "assistant", "content": g["message"]}
    sugs = list(g["suggestions"])
    st.session_state["cc_ws_welcome_cache"] = {"sig": sig, "msg": msg, "suggestions": sugs}
    return msg, sugs


if "advisor_current_conversation" not in st.session_state:
    _init_convs = _advisor_conversations() if is_logged_in else []
    st.session_state["advisor_current_conversation"] = _init_convs[0]["id"] if _init_convs else None
    st.session_state.pop("advisor_messages", None)

_welcome_msg, _proactive_suggestions = _make_welcome(profile, goal, progress)

if "advisor_messages" not in st.session_state:
    _init_cid = st.session_state.get("advisor_current_conversation")
    if can_persist and _init_cid:
        with st.spinner("加载历史对话…"):
            st.session_state["advisor_messages"] = [_welcome_msg, *_load_advisor_conversation(_init_cid)]
    else:
        st.session_state["advisor_messages"] = [_welcome_msg]

_AGENT_BADGE_SVG = (
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<circle cx="12" cy="12" r="9.5" opacity="0.88"/>'
    '<polygon points="15.8,8.2 13.4,13.4 8.2,15.8 10.6,10.6" fill="currentColor" stroke="none"/>'
    '</svg>'
)

st.markdown('<span id="cc-workspace-page"></span>', unsafe_allow_html=True)

_conv_list = _advisor_conversations() if is_logged_in else []
_cur_cid = st.session_state.get("advisor_current_conversation") if is_logged_in else None
_has_glm = bool(get_glm_api_key()) if is_logged_in else False

# 单行极简顶栏，把整屏高度让给对话与动态交付物画布
if is_logged_in:
    _badge_cls = "cc-agent-badge" if _has_glm else "cc-agent-badge cc-agent-badge--local"
    _badge_txt = "GLM 自主智能体" if _has_glm else "本地智能体"
    _store_txt = "云端同步" if can_persist else "已登录"
else:
    _badge_cls = "cc-agent-badge cc-agent-badge--local"
    _badge_txt = "🔒 游客浏览模式"
    _store_txt = "登录后解锁 AI 对话"

tb0, tb1, tb2, tb3 = st.columns([3.4, 1.15, 0.9, 1.05], gap="small")
with tb0:
    st.markdown(
        f'<div class="cc-ws-topbar">'
        f'<span class="cc-ws-logo">{_AGENT_BADGE_SVG}</span>'
        f'<span class="cc-ws-title">AI 自主规划智能体</span>'
        f'<span class="{_badge_cls}"><span class="cc-agent-dot"></span>{_badge_txt}</span>'
        f'<span class="cc-muted" style="font-size:.78rem">{_store_txt}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )
if is_logged_in:
    with tb1:
        with st.popover(f"🗂️ 历史 ({len(_conv_list)})", width="stretch"):
            st.caption("切换历史对话或清空当前会话。")
            if _conv_list:
                for _conv in _conv_list[:8]:
                    _is_cur = _conv["id"] == _cur_cid
                    _lc, _bc = st.columns([3.5, 1.3])
                    with _lc:
                        st.markdown(f"**{_conv['title']}**")
                        st.caption(f"{_conv.get('updated_at', '')} · {_conv['count']} 条")
                    with _bc:
                        if _is_cur:
                            st.markdown("✅ 当前")
                        elif st.button("打开", key=f"advisor_hist_{_conv['id']}", width="stretch"):
                            st.session_state["advisor_current_conversation"] = _conv["id"]
                            st.session_state["advisor_messages"] = [_welcome_msg, *_load_advisor_conversation(_conv["id"])]
                            st.session_state.pop("advisor_artifact", None)
                            st.session_state.pop("advisor_interview", None)
                            st.rerun()
            else:
                st.caption("还没有历史对话，发第一条消息后会自动保存。")
            if len(st.session_state.advisor_messages) > 1:
                st.divider()
                if st.button("🗑️ 清空当前对话", key="advisor_clear", width="stretch"):
                    _clear_cid = st.session_state.get("advisor_current_conversation")
                    st.session_state.advisor_messages = [_welcome_msg]
                    st.session_state["advisor_current_conversation"] = None
                    st.session_state.pop("advisor_llm_error", None)
                    st.session_state.pop("advisor_artifact", None)
                    st.session_state.pop("advisor_interview", None)
                    if can_persist and _clear_cid:
                        try:
                            clear_advisor_messages(str(user_id), conversation_id=_clear_cid)
                        except Exception:
                            pass
                        _invalidate_convs_cache()
                        st.session_state.pop("cc_ws_fb_cache", None)
                    else:
                        _threads = _guest_threads()
                        _threads[:] = [c for c in _threads if c["id"] != _clear_cid]
                        if _clear_cid and "advisor_feedback_guest" in st.session_state:
                            st.session_state["advisor_feedback_guest"].pop(_clear_cid, None)
                    st.rerun()
    with tb2:
        if st.button("➕ 新对话", key="advisor_new_conversation", width="stretch"):
            st.session_state["advisor_current_conversation"] = None
            st.session_state["advisor_messages"] = [_welcome_msg]
            st.session_state.pop("advisor_artifact", None)
            st.session_state.pop("advisor_interview", None)
            st.rerun()
    with tb3:
        with st.popover("💡 快捷任务", width="stretch"):
            st.caption("一键启动高频智能体任务：")
            for idx, q_txt in enumerate(_proactive_suggestions):
                if st.button(q_txt, key=f"advisor_pop_sug_{idx}", width="stretch"):
                    st.session_state["advisor_prefill"] = q_txt
                    st.rerun()
else:
    with tb1:
        st.button("🗂️ 历史 (0)", disabled=True, width="stretch", key="guest_hist_disabled")
    with tb2:
        st.button("💡 快捷任务", disabled=True, width="stretch", key="guest_sug_disabled")
    with tb3:
        if st.button("🔑 登录 / 注册", type="primary", width="stretch", key="guest_ws_login_btn"):
            logout()
            st.rerun()

if st.session_state.get("advisor_llm_error"):
    st.warning("⚠️ 大模型响应异常，已自动回退本地智能体回答：" + str(st.session_state["advisor_llm_error"]))

# 反馈记录（会话级缓存，点击右侧/界面交互时 0 远程查询）
def _get_fb_rows_cached(cid: str) -> list[dict]:
    if can_persist:
        fb_cache = st.session_state.get("cc_ws_fb_cache")
        if not isinstance(fb_cache, dict) or fb_cache.get("uid") != str(user_id):
            fb_cache = {"uid": str(user_id), "by_cid": {}}
            st.session_state["cc_ws_fb_cache"] = fb_cache
        if cid not in fb_cache["by_cid"]:
            try:
                fb_cache["by_cid"][cid] = load_advisor_feedback(str(user_id), str(cid))
            except Exception:
                fb_cache["by_cid"][cid] = []
        return fb_cache["by_cid"][cid]
    return list(st.session_state.get("advisor_feedback_guest", {}).get(cid, {}).values())


_feedback_by_idx: dict[int, dict] = {}
if _cur_cid:
    _fb_rows = _get_fb_rows_cached(str(_cur_cid))
    _feedback_by_idx = {int(r["message_index"]): r for r in _fb_rows}


def _store_feedback(i: int, rating: int, reason: str = "", question: str = "", answer_snippet: str = "") -> None:
    cid_target = st.session_state.get("advisor_current_conversation") or _cur_cid or "draft"
    rec = {"message_index": int(i), "rating": int(rating), "reason": reason,
           "question": question, "answer_snippet": answer_snippet[:500]}
    _feedback_by_idx[int(i)] = rec
    if can_persist:
        try:
            save_advisor_feedback(str(user_id), str(cid_target), i, rating, reason, question, answer_snippet)
        except Exception:
            pass
        fb_cache = st.session_state.get("cc_ws_fb_cache")
        if isinstance(fb_cache, dict) and fb_cache.get("uid") == str(user_id):
            rows = [r for r in fb_cache["by_cid"].get(str(cid_target), []) if int(r.get("message_index", -1)) != int(i)]
            rows.append(rec)
            fb_cache["by_cid"][str(cid_target)] = rows
        st.session_state.pop("cc_ws_all_fb_cache", None)
    else:
        st.session_state.setdefault("advisor_feedback_guest", {}).setdefault(cid_target, {})[int(i)] = rec


def _feedback_controls(i: int) -> None:
    cid_now = st.session_state.get("advisor_current_conversation") or _cur_cid or "draft"
    rec = _feedback_by_idx.get(i, {})
    current = int(rec.get("rating", 0)) or None
    val = st.feedback("thumbs", key=f"advisor_fb_{cid_now}_{i}",
                      default=(1 if current == 1 else 0 if current == -1 else None))
    rating = None
    if val is not None:
        rating = 1 if int(val) == 1 else -1
        if rating != current:
            q = st.session_state.advisor_messages[i - 1].get("content", "") if i > 0 else ""
            ans = st.session_state.advisor_messages[i].get("content", "")
            _store_feedback(i, rating, rec.get("reason", ""), q, ans)
            st.toast("已记录反馈，后续回答会参考改进")
    if (rating == -1) or (rating is None and current == -1):
        reason = st.text_input("哪里答得不好？可选，用于改进后续回答", value=rec.get("reason", ""),
                               key=f"advisor_fb_reason_{cid_now}_{i}")
        if reason and reason != rec.get("reason", ""):
            q = st.session_state.advisor_messages[i - 1].get("content", "") if i > 0 else ""
            ans = st.session_state.advisor_messages[i].get("content", "")
            _store_feedback(i, -1, reason, q, ans)


@st.cache_data(show_spinner=False, max_entries=4)
def _build_inline_report_files(prof: dict, direction_id: str, cur_goal: dict | None, prog: dict):
    md = generate_report(prof, top_n=5, direction_id=direction_id, goal=cur_goal, agent_runs=[], progress=prog)
    return build_docx_report(md), build_pdf_report(md)


def _render_inline_cards(cards: list[dict], msg_idx: int) -> None:
    """在左侧聊天气泡内只渲染轻量确认/下载/快捷按钮，把大图表与复杂表单交给右侧交付物画布。"""
    cur_prof = get_profile()
    learned_set = set(cur_prof.get("learned_courses", []))
    for ci, card in enumerate(cards or []):
        ctype = card.get("type")
        kbase = f"cop_card_{msg_idx}_{ci}"

        if ctype == "goal_action_confirm":
            act = card.get("action", "complete")
            g_obj = card.get("goal") or {}
            if st.session_state.get("goal_agent"):
                with st.container(border=True):
                    st.markdown(f"**⚠️ 确认{'完成' if act == 'complete' else '放弃'}目标：{g_obj.get('direction_name', '')}**")
                    btn_lbl = "✅ 确认标记为已完成" if act == "complete" else "❌ 确认放弃当前目标"
                    if st.button(btn_lbl, type="primary", key=f"{kbase}_confirm_goal_act", width="stretch"):
                        _save_goal_state(None)
                        st.toast("🎉 目标已标记完成！" if act == "complete" else "已放弃当前目标。")
                        st.rerun()

        elif ctype == "hitl_profile_sync":
            new_sk = card.get("new_skills") or []
            edu_chg = card.get("education_change")
            still_new = [s for s in new_sk if s not in set(cur_prof.get("skills") or [])]
            still_edu = edu_chg if (edu_chg and edu_chg != cur_prof.get("education")) else None
            if still_new or still_edu:
                with st.container(border=True):
                    st.markdown(f"**🤝 人机协同审批（HITL）· 来源：《{card.get('doc_title', '简历')}》**")
                    if still_new:
                        st.caption("拟新增技能：" + "、".join(still_new))
                    if still_edu:
                        st.caption(f"拟更新学历：{cur_prof.get('education', '')} → {still_edu}")
                    hc1, hc2 = st.columns(2)
                    with hc1:
                        if st.button("✅ 批准执行并同步画像", type="primary", key=f"{kbase}_hitl_ok", width="stretch"):
                            newp = dict(cur_prof)
                            if still_new:
                                newp["skills"] = list(dict.fromkeys([*(newp.get("skills") or []), *still_new]))
                            if still_edu:
                                newp["education"] = still_edu
                            save_profile(newp)
                            st.session_state["cc_flow_profile_saved"] = True
                            st.toast(f"✅ 已批准同步：新增 {len(still_new)} 项技能" + (f"、学历→{still_edu}" if still_edu else ""))
                            st.rerun()
                    with hc2:
                        if st.button("❌ 暂不修改", key=f"{kbase}_hitl_no", width="stretch"):
                            st.toast("已取消本次画像同步")
                            st.rerun()

        elif ctype == "save_attachment_kb":
            docs_to_save = card.get("docs") or []
            if docs_to_save and is_logged_in:
                with st.container(border=True):
                    st.caption("📎 本轮附件可一键存入「个人知识库」，供后续模拟面试与混合检索长期复用：")
                    for di, drec in enumerate(docs_to_save[:3]):
                        dname = str(drec.get("name", "附件"))
                        dtxt = str(drec.get("text", ""))
                        if not dtxt.strip():
                            continue
                        saved_flag = f"_att_saved_{msg_idx}_{di}"
                        if st.session_state.get(saved_flag):
                            st.caption(f"✅ 《{dname}》已存入个人知识库")
                        elif st.button(f"💾 将《{dname}》存入个人知识库", key=f"{kbase}_save_att_{di}", width="stretch"):
                            kb_uid = str(user_id) if can_persist else None
                            cat_guess = "简历" if "简历" in dname else ("目标JD" if "jd" in dname.lower() else "学习笔记")
                            saved_doc = add_kb_document(
                                dname.rsplit(".", 1)[0],
                                dtxt,
                                category=cat_guess,
                                filename=dname,
                                user_id=kb_uid,
                            )
                            st.session_state[saved_flag] = True
                            st.toast(f"✅ 已将《{saved_doc['title']}》存入个人知识库（{saved_doc['chunk_count']} 段切片）")
                            st.rerun()

        elif ctype == "checkin_done":
            cid_ck = card.get("course_id", "")
            cname_ck = card.get("course_name", "")
            if cid_ck and cid_ck not in learned_set:
                if st.button(f"🏁 已学完整门《{cname_ck}》？点此标已学", key=f"{kbase}_ck_done"):
                    newp = dict(cur_prof)
                    newp["learned_courses"] = sorted(learned_set | {cid_ck})
                    save_profile(newp)
                    record_completion(cid_ck)
                    st.toast(f"🏁 《{cname_ck}》已加入已学课程")
                    st.rerun()

        elif ctype == "course_card":
            c = course_by_id(card.get("course_id", ""))
            if c and c["id"] not in learned_set:
                if st.button(f"✅ 标记《{c['name']}》为已学", key=f"{kbase}_c_done"):
                    newp = dict(cur_prof)
                    newp["learned_courses"] = sorted(learned_set | {c["id"]})
                    save_profile(newp)
                    record_completion(c["id"])
                    st.toast(f"已标记《{c['name']}》为已学")
                    st.rerun()

        elif ctype == "next_courses":
            courses_list = card.get("courses") or []
            if courses_list:
                with st.container(border=True):
                    st.caption("快捷操作：直接标记已学或发起随堂小测")
                    for c in courses_list[:4]:
                        lc, rc, qc = st.columns([3.4, 1.0, 1.0])
                        with lc:
                            st.markdown(f"**《{c['name']}》** · {c.get('hours', 0)}h")
                        with rc:
                            if c["id"] in learned_set:
                                st.caption("✅ 已学")
                            elif st.button("标已学", key=f"{kbase}_done_{c['id']}", width="stretch"):
                                newp = dict(cur_prof)
                                newp["learned_courses"] = sorted(learned_set | {c["id"]})
                                save_profile(newp)
                                record_completion(c["id"])
                                st.toast(f"已标记《{c['name']}》为已学")
                                st.rerun()
                        with qc:
                            if st.button("小测", key=f"{kbase}_quiz_{c['id']}", width="stretch"):
                                st.session_state["advisor_prefill"] = f"给我出《{c['name']}》的随堂小测"
                                st.rerun()

        elif ctype == "goal_review":
            g_obj = card.get("goal") or {}
            rev_obj = card.get("review") or {}
            with st.container(border=True):
                st.progress(min(1.0, float(rev_obj.get("progress_pct", 0)) / 100))
                st.caption(
                    f"{g_obj.get('icon', '🎯')} {g_obj.get('direction_name', '')} · 第 {g_obj.get('version', 1)} 版 · "
                    f"进度 {rev_obj.get('progress_pct', 0):.0f}% · 状态 {rev_obj.get('status', '')}"
                )
                if rev_obj.get("status") in ("落后", "已到期限") and st.session_state.get("goal_agent"):
                    if st.button("🔄 一键重排剩余计划", key=f"{kbase}_replan"):
                        ng, rmsg = replan_goal(st.session_state["goal_agent"], cur_prof)
                        _save_goal_state(ng)
                        st.toast(rmsg)
                        st.rerun()

        elif ctype == "export_report":
            did_exp = card.get("direction_id") or get_selected_direction() or _cached_recommend_directions(cur_prof)[0]["id"]
            docx_b, pdf_b = _build_inline_report_files(cur_prof, did_exp, st.session_state.get("goal_agent"), _get_progress_cached())
            ec1, ec2 = st.columns(2)
            with ec1:
                st.download_button(
                    "⬇️ 下载完整报告 Word (.docx)",
                    data=docx_b,
                    file_name="career_compass_report.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary",
                    width="stretch",
                    key=f"{kbase}_docx",
                )
            with ec2:
                st.download_button(
                    "⬇️ 下载完整报告 PDF (.pdf)",
                    data=pdf_b,
                    file_name="career_compass_report.pdf",
                    mime="application/pdf",
                    width="stretch",
                    key=f"{kbase}_pdf",
                )


def _render_next_action_chips(actions: list[str], msg_idx: int) -> None:
    """在最新一条智能体回复下渲染可点击的上下文下一步行动胶囊。"""
    if not actions:
        return
    cols = st.columns(len(actions[:3]), gap="small")
    for idx, act_txt in enumerate(actions[:3]):
        with cols[idx]:
            if st.button(f"↗ {act_txt}", key=f"cop_next_{msg_idx}_{idx}", width="stretch"):
                st.session_state["advisor_prefill"] = act_txt
                st.rerun()


def _render_artifact_panel(artifact: dict | None) -> None:
    """右侧动态交付物画布（Artifacts）：按当前智能体任务渲染高密度可视化与交互面板。"""
    if not artifact:
        st.info(
            "✨ **交付物画布就绪**\n\n"
            "在左侧下达任一任务，这里会自动展开对应的可视化交付物：\n"
            "- 📋 贴岗位 JD → JD 匹配度、缺口徽章与补课清单\n"
            "- 🎯 制定计划 → 交互式甘特时间线与一键启动\n"
            "- 🎤 模拟面试 → 实时面试评分看板与答题复盘\n"
            "- 🧪 随堂小测 → 3 题交互答题与技能认证点亮\n"
            "- 📝 简历改写 → STAR 法则要点与一键复制框"
        )
        st.page_link("pages/15_个人知识库.py", label="🗂️ 去「个人知识库」上传简历 / JD / 面经 →", width="stretch")
        return

    atype = artifact.get("type")
    cur_prof = get_profile()
    learned_set = set(cur_prof.get("learned_courses", []))

    st.markdown(
        f'<div class="cc-canvas-card" style="padding:10px 14px;margin-bottom:10px">'
        f'<div class="cc-canvas-title" style="margin-bottom:0">'
        f'<span>✨ {html.escape(str(artifact.get("title", "智能体交付物")))}</span>'
        f'<span class="cc-canvas-sub">Artifact</span></div></div>',
        unsafe_allow_html=True,
    )

    if atype == "jd_gap":
        pct = float(artifact.get("match_pct", 0))
        st.metric("JD 技能匹配率", f"{pct:.0f}%", delta=f"对口方向：{artifact.get('direction_name', '')}")
        st.progress(min(1.0, pct / 100))
        matched_s = artifact.get("matched_skills") or []
        missing_s = artifact.get("missing_skills") or []
        pills_html = "".join(f'<span class="cc-pill cc-pill--green">✓ {html.escape(s)}</span>' for s in matched_s[:8]) + "".join(
            f'<span class="cc-pill cc-pill--amber">缺 {html.escape(s)}</span>' for s in missing_s[:8]
        )
        if pills_html:
            st.markdown(f'<div style="margin:6px 0 10px 0;line-height:2">{pills_html}</div>', unsafe_allow_html=True)
        st.markdown("**🎯 优先补课清单**")
        for c in (artifact.get("courses") or [])[:4]:
            lc, rc = st.columns([3.5, 1.2])
            with lc:
                st.markdown(f"**《{c['name']}》** · {c.get('hours', 0)}h")
            with rc:
                if c["id"] in learned_set:
                    st.caption("✅ 已学")
                elif st.button("标已学", key=f"art_jd_done_{c['id']}", width="stretch"):
                    newp = dict(cur_prof)
                    newp["learned_courses"] = sorted(learned_set | {c["id"]})
                    save_profile(newp)
                    record_completion(c["id"])
                    st.toast(f"已标记《{c['name']}》为已学")
                    st.rerun()
        jd_did = artifact.get("direction_id")
        if jd_did:
            a1, a2 = st.columns(2)
            with a1:
                if st.button("🎯 启动 8 周冲刺目标", type="primary", key="art_jd_start", width="stretch"):
                    jd_draft = build_goal_plan(cur_prof, jd_did, 8, int(cur_prof.get("weekly_hours", 10)), f"针对目标 JD 8 周冲刺 {artifact.get('direction_name', '')}")
                    _save_goal_state(start_goal(jd_draft))
                    set_selected_direction(jd_did)
                    st.session_state["cc_flow_plan_confirmed"] = True
                    st.toast(f"🎯 已按 JD 方向启动冲刺目标：{artifact.get('direction_name', '')}")
                    st.rerun()
            with a2:
                if st.button("🎤 按 JD 开模拟面试", key="art_jd_interview", width="stretch"):
                    st.session_state["advisor_prefill"] = f"按 {artifact.get('direction_name', '')} 给我开一场 3 题模拟面试"
                    st.rerun()

    elif atype == "goal_draft":
        draft = artifact.get("draft") or {}
        c1, c2, c3 = st.columns(3)
        c1.metric("目标周期", f"{draft.get('target_weeks', '')} 周")
        c2.metric("每周投入", f"{draft.get('weekly_hours', '')} h")
        c3.metric("预计完成", f"{draft.get('estimated_weeks', '')} 周")
        (st.success if draft.get("feasible") else st.warning)(draft.get("verdict", ""))
        b1, b2 = st.columns(2)
        with b1:
            if st.button("✅ 采纳并启动目标", type="primary", key="art_goal_adopt", width="stretch"):
                _save_goal_state(start_goal(draft))
                set_selected_direction(draft["direction_id"])
                st.session_state["cc_flow_direction_chosen"] = True
                st.session_state["cc_flow_plan_confirmed"] = True
                st.toast(f"🎯 已启动目标：{draft['direction_name']}")
                st.rerun()
        with b2:
            if not draft.get("feasible") and draft.get("required_weekly"):
                if st.button(f"⚡ 改每周 {draft['required_weekly']}h 启动", key="art_goal_adj_w", width="stretch"):
                    adj = build_goal_plan(cur_prof, draft["direction_id"], draft["target_weeks"], draft["required_weekly"], draft["goal_text"])
                    _save_goal_state(start_goal(adj))
                    set_selected_direction(adj["direction_id"])
                    st.toast(f"🎯 已按每周 {adj['weekly_hours']}h 启动目标")
                    st.rerun()
            elif not draft.get("feasible") and draft.get("estimated_weeks"):
                if st.button(f"🗓️ 顺延 {draft['estimated_weeks']} 周启动", key="art_goal_adj_t", width="stretch"):
                    adj = build_goal_plan(cur_prof, draft["direction_id"], draft["estimated_weeks"], draft["weekly_hours"], draft["goal_text"])
                    _save_goal_state(start_goal(adj))
                    set_selected_direction(adj["direction_id"])
                    st.toast(f"🎯 已按 {adj['target_weeks']} 周启动目标")
                    st.rerun()
        rows = draft.get("plan_rows") or []
        if rows:
            df_g = pd.DataFrame(rows)
            df_g["weeks"] = df_g["week_end"] - df_g["week_start"] + 1
            fig = px.bar(
                df_g.head(10),
                x="weeks",
                y="course",
                base="week_start",
                orientation="h",
                color="stage_name",
                labels={"weeks": "周数", "course": "", "stage_name": "阶段"},
                color_discrete_sequence=["#6366f1", "#0ea5e9", "#10b981", "#f59e0b"],
            )
            fig.update_layout(height=280, margin=dict(l=0, r=10, t=8, b=0), legend=dict(orientation="h", y=-0.22))
            st.plotly_chart(fig, width="stretch")

    elif atype == "directions_compare":
        details = artifact.get("details") or []
        if details:
            df_c = pd.DataFrame([{"方向": d["name"], "匹配度(%)": d["total_score"], "预计周数": d["estimated_weeks"]} for d in details])
            fig = px.bar(df_c, x="方向", y="匹配度(%)", text="匹配度(%)", color="方向", color_discrete_sequence=["#4f46e5", "#0ea5e9", "#10b981", "#f59e0b"])
            fig.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
            fig.update_layout(height=230, margin=dict(l=0, r=10, t=24, b=0), showlegend=False, yaxis_range=[0, 110])
            st.plotly_chart(fig, width="stretch")
            for d in details:
                lc, rc = st.columns([3.2, 1.3])
                with lc:
                    st.markdown(f"**{d['name']}** · {d['total_score']:.1f}% · 预计 **{d['estimated_weeks']} 周**")
                    st.caption("缺口：" + ("、".join(d["missing_skills"][:4]) or "无"))
                with rc:
                    if st.button("选此方向", key=f"art_cmp_pick_{d['id']}", width="stretch"):
                        set_selected_direction(d["id"])
                        st.session_state["cc_flow_direction_chosen"] = True
                        st.toast(f"已聚焦方向：{d['name']}")
                        st.rerun()

    elif atype == "mock_interview":
        iv = st.session_state.get("advisor_interview") or artifact.get("state") or {}
        qs = iv.get("questions") or []
        evs = iv.get("evaluations") or []
        total_q = len(qs)
        done_q = len(evs)
        m1, m2 = st.columns(2)
        m1.metric("面试进度", f"{done_q} / {total_q} 题")
        m2.metric("当前均分", f"{iv['avg_score']} 分" if iv.get("avg_score") is not None else "待评分")
        st.progress(done_q / max(1, total_q))
        if iv.get("active") and done_q < total_q:
            cur_q = qs[done_q]
            st.info(f"**当前第 {done_q + 1} 题（{cur_q['topic']}）**\n\n{cur_q['question']}")
            st.caption("直接在左侧对话框输入你的回答即可获得实时评分与追问。")
        else:
            weak = iv.get("weak_skills") or []
            st.success("🏁 本场模拟面试已完成！" + (f"薄弱项：{'、'.join(weak)}" if weak else "各项回答整体均衡！"))
            if weak:
                iv_b1, iv_b2 = st.columns(2)
                with iv_b1:
                    if st.button(f"🧪 测一测「{weak[0]}」", type="primary", key="art_iv_quiz", width="stretch"):
                        st.session_state["advisor_prefill"] = f"针对 {weak[0]} 给我出 3 道随堂诊断小测"
                        st.rerun()
                with iv_b2:
                    iv_did = iv.get("direction_id")
                    if iv_did and st.button("✅ 批准：生成薄弱项冲刺计划", key="art_iv_hitl_plan", width="stretch"):
                        iv_draft = build_goal_plan(
                            cur_prof,
                            iv_did,
                            int(cur_prof.get("target_weeks", 8) or 8),
                            int(cur_prof.get("weekly_hours", 10) or 10),
                            f"针对模拟面试薄弱项（{'、'.join(weak[:2])}）冲刺 {iv.get('direction_name', '')}",
                        )
                        _save_goal_state(start_goal(iv_draft))
                        set_selected_direction(iv_did)
                        st.session_state["cc_flow_plan_confirmed"] = True
                        st.toast(f"✅ 已批准并启动「{iv.get('direction_name', '')}」冲刺学习计划")
                        st.rerun()
        for ev in evs:
            with st.expander(f"第 {ev['question_id']} 题 · {ev['topic']} — {ev['score']} 分", expanded=False):
                st.markdown(f"**✅ 亮点**：{ev['strengths']}")
                st.markdown(f"**📌 建议**：{ev['gaps']}")
                st.caption("参考要点：" + "；".join(ev.get("reference_points", [])))

    elif atype == "skill_quiz":
        target_name = artifact.get("target_name", "")
        items = artifact.get("items") or []
        cid = artifact.get("course_id")
        st.caption(f"完成全部 {len(items)} 题并提交批改，答对 ≥ 2 题即可认证掌握「{target_name}」。")
        picks = {}
        for item in items:
            picks[item["id"]] = st.radio(
                f"{item['id']}. {item['question']}",
                options=list(range(len(item["options"]))),
                format_func=lambda idx, opts=item["options"]: opts[idx],
                key=f"art_quiz_q_{target_name}_{item['id']}",
            )
        if st.button("📝 提交批改", type="primary", key=f"art_quiz_submit_{target_name}", width="stretch"):
            correct = sum(1 for it in items if picks.get(it["id"]) == it["answer_idx"])
            st.session_state[f"art_quiz_res_{target_name}"] = (correct, len(items))
        res = st.session_state.get(f"art_quiz_res_{target_name}")
        if res:
            correct, total_n = res
            if correct >= max(1, total_n - 1):
                st.success(f"🎉 批改通过！答对 {correct} / {total_n} 题。")
                if st.button(f"🏅 认证点亮「{target_name}」到个人画像", type="primary", key=f"art_quiz_award_{target_name}", width="stretch"):
                    newp = dict(cur_prof)
                    if cid:
                        newp["learned_courses"] = sorted(learned_set | {cid})
                        record_completion(cid)
                    known_map = {s.lower(): s for s in all_skill_names()}
                    canon = known_map.get(target_name.lower())
                    if canon and canon not in newp.get("skills", []):
                        newp.setdefault("skills", []).append(canon)
                    save_profile(newp)
                    st.toast(f"🏅 已认证并同步「{target_name}」到你的画像！")
                    st.rerun()
            else:
                st.warning(f"答对 {correct} / {total_n} 题，建议再复习一下要点后再测：")
            for it in items:
                st.caption(f"第 {it['id']} 题解析：{it['explanation']}")

    elif atype == "resume_star":
        kws = artifact.get("keywords") or []
        if kws:
            kw_html = "".join(f'<span class="cc-pill">{html.escape(k)}</span>' for k in kws)
            st.markdown(f'<div style="margin-bottom:8px;line-height:2">🎯 对齐关键词：{kw_html}</div>', unsafe_allow_html=True)
        st.caption("点击代码块右上角即可一键复制粘贴进简历：")
        st.code(artifact.get("copy_text", ""), language="markdown")
        st.caption(artifact.get("tips", ""))
        rb1, rb2 = st.columns(2)
        with rb1:
            if st.button("💾 批准存入个人知识库", key="art_resume_save_kb", width="stretch"):
                if is_logged_in:
                    kb_uid = str(user_id) if can_persist else None
                    saved_doc = add_kb_document(
                        f"STAR简历亮点 · {artifact.get('target_role', '项目改写')}",
                        artifact.get("copy_text", ""),
                        category="简历",
                        user_id=kb_uid,
                    )
                    st.toast(f"✅ 已存入个人知识库《{saved_doc['title']}》（已自动建索引）")
                    st.rerun()
                else:
                    st.toast("🔒 个人知识库仅对登录账号开放")
        with rb2:
            if st.button("🎤 按这段简历开模拟面试", type="primary", key="art_resume_iv", width="stretch"):
                st.session_state["advisor_prefill"] = f"按 {artifact.get('target_role', '')} 给我开一场 3 题模拟面试"
                st.rerun()

    elif atype == "hitl_profile_sync":
        st.caption(f"📄 来源文档：《{artifact.get('doc_title', '简历')}》 · 人机协同（HITL）变更审批")
        new_sk = [s for s in (artifact.get("new_skills") or []) if s not in set(cur_prof.get("skills") or [])]
        edu_chg = artifact.get("education_change")
        edu_chg = edu_chg if (edu_chg and edu_chg != cur_prof.get("education")) else None
        if not new_sk and not edu_chg:
            st.success("✅ 该简历识别到的技能与学历均已同步到你的个人画像。")
        else:
            if new_sk:
                pills_h = "".join(f'<span class="cc-pill cc-pill--green">+ {html.escape(s)}</span>' for s in new_sk)
                st.markdown(f'<div style="margin:6px 0 10px 0;line-height:2"><b>拟新增技能：</b>{pills_h}</div>', unsafe_allow_html=True)
            if edu_chg:
                st.info(f"🎓 拟更新学历：**{cur_prof.get('education', '未填')}** → **{edu_chg}**")
            hb1, hb2 = st.columns(2)
            with hb1:
                if st.button("✅ 批准执行并同步画像", type="primary", key="art_hitl_sync_ok", width="stretch"):
                    newp = dict(cur_prof)
                    if new_sk:
                        newp["skills"] = list(dict.fromkeys([*(newp.get("skills") or []), *new_sk]))
                    if edu_chg:
                        newp["education"] = edu_chg
                    save_profile(newp)
                    st.session_state["cc_flow_profile_saved"] = True
                    st.toast(f"✅ 已批准同步 {len(new_sk)} 项技能到个人画像！")
                    st.rerun()
            with hb2:
                if st.button("❌ 驳回提案", key="art_hitl_sync_no", width="stretch"):
                    st.session_state.pop("advisor_artifact", None)
                    st.toast("已驳回本次画像同步提案")
                    st.rerun()
        if artifact.get("evidence_snippet"):
            with st.expander("👀 查看简历抽取原文片段", expanded=False):
                st.write(artifact["evidence_snippet"] + "…")

    elif atype == "kb_sources":
        mode = artifact.get("mode", "bm25")
        conf = artifact.get("confidence", "medium")
        grounded = artifact.get("grounded", True)
        retried = bool(artifact.get("retried", False))
        mode_badge = "🧬 向量 + BM25 混合检索" if mode == "hybrid_vector" else "📝 BM25 文本检索"
        conf_badge = {"high": "🟢 高相关", "medium": "🟡 中相关", "low": "🟠 低相关"}.get(conf, conf)
        st.caption(
            f"**{mode_badge}** · 置信度：**{conf_badge}**"
            + (" · 🔄 已触发二次扩检" if retried else "")
        )
        if artifact.get("rewritten_query") and artifact.get("rewritten_query") != artifact.get("query"):
            st.caption(f"🔎 Self-RAG 改写查询：`{artifact['rewritten_query']}`")
        if not grounded and artifact.get("abstention_hint"):
            st.warning(artifact["abstention_hint"])
        for idx, h in enumerate(artifact.get("hits") or [], 1):
            score_txt = (
                f"向量 {h['vec_score']:.2f} · RRF {h['score']}"
                if h.get("vec_score") is not None
                else f"相关度 {h.get('score', 0)}"
            )
            cite_lbl = h.get("citation") or f"[来源：{h.get('title', '')} #{idx}]"
            with st.container(border=True):
                st.markdown(f"**{html.escape(cite_lbl)}** · [{html.escape(str(h.get('category', '')))}]")
                st.caption(score_txt)
                st.write(h.get("content", ""))


def _render_overview_canvas() -> None:
    """右侧「我的总览」模式：实时同步画像、Top 3、进行中目标与 7 天打卡（全走会话缓存，切换零延迟）。"""
    p_now = get_profile()
    recs_now = _cached_recommend_directions(p_now)
    top3_now = recs_now[:3]
    goal_now = st.session_state.get("goal_agent")
    prog_now = _get_progress_cached()
    stats_now = get_stats(prog_now)
    pct_now = profile_completeness(p_now)

    mem_items = _get_memories_cached()
    mem_html = ""
    if mem_items:
        mem_preview = html.escape("；".join(str(m.get("content", "")) for m in mem_items[:3] if m.get("content")))
        mem_html = f'<div class="cc-memory-strip" style="margin-top:8px;font-size:.78rem">🧠 {mem_preview}</div>'
    st.markdown(
        f'<div class="cc-canvas-card">'
        f'<div class="cc-canvas-title"><span>👤 实时画像</span><span class="cc-canvas-sub">完整度 {pct_now}%</span></div>'
        f'<div style="font-size:.86rem;color:#334155;line-height:1.6">{html.escape(summary_line(p_now))}</div>'
        f'<div class="cc-side-progress" style="margin:8px 0 0 0"><div style="width:{pct_now}%"></div></div>'
        f'{mem_html}</div>',
        unsafe_allow_html=True,
    )

    rows_html = "".join(
        f'<div class="cc-mini-row">'
        f'<div class="cc-mini-top"><span>{r["icon"]} {html.escape(r["name"])}</span>'
        f'<span class="cc-mini-score">{r["total_score"]:.1f}%</span></div>'
        f'<div class="cc-mini-bar"><div style="width:{min(100, int(r["total_score"]))}%"></div></div>'
        f'</div>'
        for r in top3_now
    )
    st.markdown(
        f'<div class="cc-canvas-card">'
        f'<div class="cc-canvas-title"><span>🎯 Top 3 就业方向</span><span class="cc-canvas-sub">实时四维打分</span></div>'
        f'{rows_html}</div>',
        unsafe_allow_html=True,
    )

    if goal_now and goal_now.get("status") == "active":
        rev_now = review_goal(goal_now, p_now, prog_now)
        try:
            deadline = date.fromisoformat(str(goal_now["start_date"])[:10]) + timedelta(weeks=int(goal_now.get("target_weeks", 12)))
            dl_txt = f"距截止 {max(0, (deadline - date.today()).days)} 天"
        except Exception:
            dl_txt = ""
        cur_c = "、".join(rev_now.get("current_courses")[:2]) or (rev_now["next_courses"][0] if rev_now.get("next_courses") else "暂无")
        st.markdown(
            f'<div class="cc-canvas-card">'
            f'<div class="cc-canvas-title"><span>🗓️ 当前目标 · 第 {goal_now.get("version", 1)} 版</span>'
            f'<span class="cc-canvas-sub">{html.escape(rev_now["status"])}</span></div>'
            f'<div style="font-size:.9rem;font-weight:700;color:#1e1b4b">{goal_now.get("icon", "🎯")} {html.escape(str(goal_now.get("direction_name", "")))}</div>'
            f'<div style="font-size:.8rem;color:#64748b;margin:3px 0 8px 0">进度 {rev_now["progress_pct"]:.0f}% · 第 {rev_now["current_week"]}/{goal_now.get("target_weeks", 12)} 周 · 每周 {goal_now.get("weekly_hours", 10)}h · {dl_txt}</div>'
            f'<div class="cc-mini-bar"><div style="width:{min(100, int(rev_now["progress_pct"]))}%"></div></div>'
            f'<div style="font-size:.8rem;color:#334155;margin-top:8px">📌 本周优先：{html.escape(cur_c)}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="cc-canvas-card">'
            '<div class="cc-canvas-title"><span>🗓️ 学习目标</span><span class="cc-canvas-sub">未启动</span></div>'
            '<div style="font-size:.83rem;color:#64748b;line-height:1.6">在左侧说一句目标或贴一段 JD，智能体会自动在交付物画布里生成计划并启动。</div>'
            '</div>',
            unsafe_allow_html=True,
        )

    dots_html = "".join(
        f'<div class="cc-week-dot {"cc-week-dot--on" if d["checked"] else ""}"><div>{d["label"][-2:].lstrip("/")}</div><b>{"✓" if d["checked"] else "·"}</b></div>'
        for d in stats_now["last7"]
    )
    st.markdown(
        f'<div class="cc-canvas-card">'
        f'<div class="cc-canvas-title"><span>🔥 学习打卡</span><span class="cc-canvas-sub">连续 {stats_now["streak"]} 天 · {stats_now["total_minutes"]} 分钟</span></div>'
        f'<div class="cc-week-dots">{dots_html}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    st.page_link("pages/15_个人知识库.py", label="🗂️ 个人知识库（上传简历 / JD / 面经）", width="stretch")
    q1, q2 = st.columns(2)
    with q1:
        st.page_link("pages/3_学习路线.py", label="🗺️ 路线与计划", width="stretch")
    with q2:
        st.page_link("pages/7_报告导出.py", label="📄 报告中心", width="stretch")


for _toast_msg in st.session_state.pop("_advisor_pending_toasts", []):
    st.toast(_toast_msg)

# ── 双栏主体：左对话工作台 + 右动态交付物/总览画布 ──────────────────────────
chat_col, canvas_col = st.columns([1.85, 1.15], gap="medium")

clicked = None
with chat_col:
    chat_box = st.container(height=680, border=True, key="cc-chat-scroll")
    with chat_box:
        total_msgs = len(st.session_state.advisor_messages)
        for _i, m in enumerate(st.session_state.advisor_messages):
            is_user = m["role"] == "user"
            with st.chat_message(m["role"], avatar="👤" if is_user else "🧭"):
                if is_user:
                    st.markdown('<span class="cc-msg-user"></span>', unsafe_allow_html=True)
                    _atts = m.get("attachments") or []
                    if _atts:
                        _att_pills = "".join(
                            f'<span class="cc-pill">{"🖼️" if a.get("is_image") else "📎"} {html.escape(str(a.get("name", "")))}</span>'
                            for a in _atts
                        )
                        st.markdown(f'<div style="margin-bottom:6px;line-height:1.9">{_att_pills}</div>', unsafe_allow_html=True)
                    _imgs = m.get("image_previews") or []
                    if _imgs:
                        _img_cols = st.columns(min(3, len(_imgs)))
                        for _ii, _img in enumerate(_imgs[:3]):
                            with _img_cols[_ii]:
                                st.image(_img["bytes"], caption=_img.get("name", ""), width=180)
                if not is_user and m.get("steps"):
                    with st.expander(f"⚡ 执行计划与工具轨迹（{len(m['steps'])} 步）", expanded=False):
                        for s in m["steps"]:
                            icon = "✅" if s.get("ok", True) else "⚠️"
                            st.markdown(f"{icon} **{s['step']}. {s['label']}** (`{s['tool']}`) — {s['summary']}")
                st.markdown(m["content"])
                if not is_user and m.get("cards"):
                    _render_inline_cards(m["cards"], _i)
                if not is_user and _i == total_msgs - 1 and m.get("next_actions"):
                    _render_next_action_chips(m["next_actions"], _i)
                if not is_user and _i > 0:
                    _feedback_controls(_i)

        _init_sug_ph = st.empty()
        if not is_logged_in:
            st.info(
                "🔒 **当前为游客浏览模式**：AI 自主规划对话、模拟面试、JD 缺口分析、随堂小测、STAR 简历改写与个人知识库向量检索仅对**登录账号**开放。\n\n"
                "你仍可免费浏览左侧全部功能页面（方向探索、路线与计划、课程库、专业与职业百科），或点击下方按钮登录/注册后立即解锁全部 AI 智能体能力。"
            )
            with _init_sug_ph.container():
                st.caption("登录后可一键发起的智能体任务预览：")
                for row_start in (0, 2):
                    cols = st.columns(2)
                    for idx, q_txt in enumerate(_proactive_suggestions[row_start:row_start + 2], start=row_start):
                        with cols[idx - row_start]:
                            st.button(q_txt, key=f"advisor_suggest_guest_{idx}", disabled=True, width="stretch")
                if st.button("🔑 立即登录 / 注册，解锁 AI 自主规划智能体", type="primary", width="stretch", key="guest_chat_login_btn"):
                    logout()
                    st.rerun()
        elif len(st.session_state.advisor_messages) <= 1:
            with _init_sug_ph.container():
                for row_start in (0, 2):
                    cols = st.columns(2)
                    for idx, q_txt in enumerate(_proactive_suggestions[row_start:row_start + 2], start=row_start):
                        with cols[idx - row_start]:
                            if st.button(q_txt, key=f"advisor_suggest_{idx}", width="stretch"):
                                clicked = q_txt

# ── 先渲染右侧画布，再执行耗时的智能体推理，避免提问等待期间右侧变白/灰显 ──
with canvas_col:
    _has_art = bool(st.session_state.get("advisor_artifact"))
    _canvas_options = ["✨ 本轮交付物", "📊 我的总览"]
    if st.session_state.pop("_advisor_switch_to_artifact", False):
        st.session_state["advisor_canvas_mode"] = "✨ 本轮交付物"
    elif st.session_state.get("advisor_canvas_mode") not in _canvas_options:
        st.session_state["advisor_canvas_mode"] = "✨ 本轮交付物" if _has_art else "📊 我的总览"
    _canvas_mode = st.segmented_control(
        "画布视图",
        options=_canvas_options,
        required=True,
        label_visibility="collapsed",
        key="advisor_canvas_mode",
    ) or "📊 我的总览"
    with st.container(height=630, border=False, key="cc-canvas-scroll"):
        if _canvas_mode == "✨ 本轮交付物":
            _render_artifact_panel(st.session_state.get("advisor_artifact"))
        else:
            _render_overview_canvas()

_prefill = st.session_state.pop("advisor_prefill", None)
_uploaded_files = []
if is_logged_in:
    _raw_chat_input = st.chat_input(
        "说一句指令、粘贴 JD，或点左侧 📎 上传简历 / 文档 / 截图提问…",
        key="advisor_chat_input",
        accept_file="multiple",
        file_type=["pdf", "docx", "md", "txt", "png", "jpg", "jpeg", "webp"],
        max_upload_size=20,
    )
    if _raw_chat_input is not None:
        if isinstance(_raw_chat_input, str):
            prompt = _raw_chat_input.strip() or None
        else:
            prompt = str(getattr(_raw_chat_input, "text", "") or "").strip() or None
            _uploaded_files = list(getattr(_raw_chat_input, "files", None) or [])
    else:
        prompt = None
    if not prompt and _uploaded_files:
        prompt = "请帮我分析我刚上传的附件/图片内容，并结合我的个人画像给出针对性建议"
    if not prompt and _prefill:
        prompt = _prefill
else:
    if _prefill:
        st.toast("🔒 AI 对话仅对登录账号开放，请先登录或注册")
    st.chat_input(
        "🔒 游客仅可浏览界面，请登录或注册账号后使用 AI 智能体对话与文件上传…",
        disabled=True,
        key="advisor_chat_input_guest",
    )
    prompt = None

if is_logged_in and (prompt or clicked or _uploaded_files):
    _init_sug_ph.empty()
    text = prompt or clicked or "请帮我分析上传的附件"
    _raw_attachments = [
        {"name": f.name, "bytes": f.getvalue(), "mime": getattr(f, "type", "") or ""}
        for f in _uploaded_files
    ]
    _att_meta = [
        {"name": a["name"], "is_image": a["mime"].startswith("image/") or a["name"].lower().endswith((".png", ".jpg", ".jpeg", ".webp"))}
        for a in _raw_attachments
    ]
    _img_previews = [
        {"name": a["name"], "bytes": a["bytes"], "mime": a["mime"]}
        for a, m in zip(_raw_attachments, _att_meta)
        if m["is_image"] and len(a["bytes"]) <= 4 * 1024 * 1024
    ][:3]
    conv_id = st.session_state.get("advisor_current_conversation")
    if not conv_id:
        conv_id = _new_advisor_conversation_id()
        st.session_state["advisor_current_conversation"] = conv_id
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.advisor_messages[1:]]

    with chat_box:
        with st.chat_message("user", avatar="👤"):
            st.markdown('<span class="cc-msg-user"></span>', unsafe_allow_html=True)
            if _att_meta:
                _att_pills = "".join(
                    f'<span class="cc-pill">{"🖼️" if a["is_image"] else "📎"} {html.escape(a["name"])}</span>'
                    for a in _att_meta
                )
                st.markdown(f'<div style="margin-bottom:6px;line-height:1.9">{_att_pills}</div>', unsafe_allow_html=True)
            if _img_previews:
                _ic = st.columns(min(3, len(_img_previews)))
                for _ii, _im in enumerate(_img_previews):
                    with _ic[_ii]:
                        st.image(_im["bytes"], caption=_im["name"], width=180)
            st.markdown(text)

        _new_prefs = remember_preferences(str(user_id) if can_persist else None, text)
        if _new_prefs:
            st.session_state.setdefault("_advisor_pending_toasts", []).append("🧠 已记住你的偏好：" + "；".join(_new_prefs))
        if can_persist:
            _all_fb_cache = st.session_state.get("cc_ws_all_fb_cache")
            if isinstance(_all_fb_cache, dict) and _all_fb_cache.get("uid") == str(user_id):
                _all_fb = _all_fb_cache["rows"]
            else:
                try:
                    _all_fb = load_advisor_feedback(str(user_id), None, 200)
                except Exception:
                    _all_fb = []
                st.session_state["cc_ws_all_fb_cache"] = {"uid": str(user_id), "rows": _all_fb}
        else:
            _all_fb = [r for conv in st.session_state.get("advisor_feedback_guest", {}).values() for r in conv.values()]
        _fb_hint = build_feedback_guidance(_all_fb)
        _mem_items = _get_memories_cached()
        _mem_text = "；".join(str(m.get("content", "")) for m in _mem_items if m.get("content")) if _mem_items else ""

        with st.chat_message("assistant", avatar="🧭"):
            _cancel_event = threading.Event()
            st.session_state["_advisor_active_cancel"] = _cancel_event

            def _request_stop_analysis() -> None:
                _ev = st.session_state.get("_advisor_active_cancel")
                if _ev is not None:
                    _ev.set()
                st.session_state.setdefault("_advisor_pending_toasts", []).append("⏹️ 已停止本次分析，你可以修改问题后重新发送")

            _stop_slot = st.empty()
            with _stop_slot.container():
                _sc1, _sc2 = st.columns([3.8, 1.2], gap="small")
                with _sc1:
                    st.caption("智能体分析中，可随时点击右侧按钮中止：")
                with _sc2:
                    st.button("⏹️ 停止分析", key="advisor_stop_analysis_btn", on_click=_request_stop_analysis, width="stretch")

            _step_q: queue.Queue = queue.Queue()
            _turn_box: dict = {}
            _err_box: dict = {}
            _prof_snap = get_profile()
            _goal_snap = st.session_state.get("goal_agent")
            _prog_snap = _get_progress_cached()
            _sel_dir_snap = get_selected_direction()
            _iv_snap = st.session_state.get("advisor_interview")
            _uid_snap = str(user_id) if can_persist else None

            _att_result_box: dict = {}

            def _worker() -> None:
                try:
                    _effective_text = text
                    if _raw_attachments:
                        _step_q.put({
                            "step": 0,
                            "tool": "process_attachments",
                            "label": "解析上传的文件与图片",
                            "summary": "、".join(a["name"] for a in _raw_attachments[:3]),
                            "ok": True,
                        })
                        _att_res = process_chat_attachments(_raw_attachments, user_prompt=text)
                        _att_result_box["res"] = _att_res
                        if _att_res.get("context_block"):
                            _effective_text = f"{text}\n\n{_att_res['context_block']}"
                    _turn_box["turn"] = run_copilot_turn(
                        _effective_text,
                        profile=_prof_snap,
                        goal=_goal_snap,
                        progress=_prog_snap,
                        selected_direction_id=_sel_dir_snap,
                        interview_state=_iv_snap,
                        user_id=_uid_snap,
                        history=history,
                        memory_text=_mem_text,
                        feedback_hint=_fb_hint,
                        checkin_fn=lambda cid, mins, note: record_checkin(cid, minutes=mins, note=note),
                        complete_fn=lambda cid: record_completion(cid),
                        use_llm=True,
                        on_step=lambda s: _step_q.put(s),
                        cancel_event=_cancel_event,
                    )
                except Exception as exc:
                    _err_box["err"] = exc

            _worker_thread = threading.Thread(target=_worker, daemon=True)
            try:
                from streamlit.runtime.scriptrunner import add_script_run_ctx

                add_script_run_ctx(_worker_thread)
            except Exception:
                pass
            _worker_thread.start()

            try:
                with st.status("🧭 智能体正在拆解任务并调度工具…", expanded=True) as status:
                    while _worker_thread.is_alive() or not _step_q.empty():
                        try:
                            s = _step_q.get(timeout=0.15)
                            icon = "✅" if s.get("ok", True) else "⚠️"
                            st.markdown(f"{icon} **{s['step']}. {s['label']}** (`{s['tool']}`) — {s['summary']}")
                        except queue.Empty:
                            pass
                    if "err" in _err_box:
                        raise _err_box["err"]
                    turn = _turn_box.get("turn") or {"cancelled": True, "steps": []}
                    if turn.get("cancelled"):
                        status.update(label="⏹️ 已停止本次分析", state="error", expanded=False)
                    else:
                        src_tag = "GLM 自主决策" if turn.get("decision_source") == "glm_react" else "本地知识库引擎"
                        status.update(
                            label=f"✅ 已完成 {len(turn['steps'])} 步工具调用 · {src_tag}",
                            state="complete",
                            expanded=False,
                        )
            finally:
                _cancel_event.set()
                st.session_state.pop("_advisor_active_cancel", None)
                _stop_slot.empty()

            if turn.get("cancelled"):
                st.rerun()

            if turn["profile_changed"]:
                save_profile(turn["profile"])
                st.session_state["cc_flow_profile_saved"] = True
            if turn["goal_changed"]:
                _save_goal_state(turn["goal"])
            if turn.get("interview_changed"):
                st.session_state["advisor_interview"] = turn["interview_state"]
                if can_persist:
                    try:
                        save_interview_state_db(str(user_id), turn["interview_state"])
                    except Exception:
                        pass
            if turn.get("selected_direction_id"):
                set_selected_direction(turn["selected_direction_id"])
            if turn.get("artifact"):
                st.session_state["advisor_artifact"] = turn["artifact"]
                st.session_state["_advisor_switch_to_artifact"] = True

            # 记录到 Agent 运行表
            if turn.get("artifact") or turn["goal_changed"]:
                _draft_obj = (turn.get("artifact") or {}).get("draft") or turn["goal"] or {}
                save_agent_run(
                    {
                        "run_id": f"cop-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}",
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                        "goal_text": text[:200],
                        "parsed": (turn.get("artifact") or {}).get("parsed") or {},
                        "steps": turn["steps"],
                        "draft": _draft_obj,
                        "evaluation": {
                            **(evaluate_plan(_draft_obj) if isinstance(_draft_obj, dict) and _draft_obj.get("direction_id") else {"passed": True}),
                            "trace": turn.get("trace") or {},
                        },
                        "decision_source": turn.get("decision_source", "rule"),
                        "status": "completed",
                    },
                    str(user_id) if can_persist else None,
                )

            _att_res_done = _att_result_box.get("res") or {}
            for _w in _att_res_done.get("warnings") or []:
                st.session_state.setdefault("_advisor_pending_toasts", []).append(f"⚠️ {_w}")
            _cards_out = list(turn.get("cards") or [])
            if _att_res_done.get("doc_records"):
                _cards_out.append({"type": "save_attachment_kb", "docs": _att_res_done["doc_records"]})

            st.session_state.advisor_messages.append({
                "role": "user",
                "content": text,
                "attachments": _att_meta,
                "image_previews": _img_previews,
            })
            assistant_record = {
                "role": "assistant",
                "content": turn["answer"],
                "steps": turn["steps"],
                "cards": _cards_out,
                "next_actions": turn.get("next_actions") or [],
            }
            st.session_state.advisor_messages.append(assistant_record)

            def _sync_guest_thread() -> None:
                if can_persist:
                    return
                _threads = _guest_threads()
                _rec = next((c for c in _threads if c["id"] == conv_id), None)
                _now = datetime.now().strftime("%m-%d %H:%M")
                _plain_msgs = [{"role": m["role"], "content": m["content"]} for m in st.session_state.advisor_messages[1:]]
                if _rec is None:
                    _threads.append({
                        "id": conv_id,
                        "title": text.strip().replace("\n", " ")[:28] or "未命名对话",
                        "created_at": _now,
                        "updated_at": _now,
                        "messages": _plain_msgs,
                    })
                else:
                    _rec["messages"] = _plain_msgs
                    _rec["updated_at"] = _now

            _sync_guest_thread()

            answer_text = turn["answer"]
            if turn.get("decision_source") == "glm_react":
                st.markdown(answer_text)
                st.session_state.pop("advisor_llm_error", None)
            else:
                if turn.get("llm_error"):
                    st.session_state["advisor_llm_error"] = turn["llm_error"]
                    st.markdown(answer_text)
                else:
                    try:
                        if get_glm_api_key():
                            streamed = st.write_stream(
                                stream_copilot_reply(
                                    text,
                                    turn["profile"],
                                    turn["answer"],
                                    turn["steps"],
                                    history=history,
                                    memory_text=_mem_text,
                                    feedback_hint=_fb_hint,
                                )
                            )
                            if isinstance(streamed, str) and streamed.strip():
                                answer_text = streamed
                            elif streamed is not None:
                                joined = "".join(str(x) for x in streamed).strip()
                                if joined:
                                    answer_text = joined
                        else:
                            st.markdown(answer_text)
                    except Exception as e:
                        st.markdown(answer_text)
                        st.session_state["advisor_llm_error"] = str(e)[:200]
                    else:
                        st.session_state.pop("advisor_llm_error", None)

            assistant_record["content"] = answer_text
            _sync_guest_thread()

    turn_messages = [
        {"role": "user", "content": text},
        {"role": "assistant", "content": answer_text},
    ]
    if can_persist:
        try:
            append_advisor_messages(str(user_id), turn_messages, conversation_id=conv_id)
        except Exception:
            pass
        _upsert_convs_cache(conv_id, text)

    # 立即轻量刷新（全部走会话缓存，0 远程查询），同步最新交付物画布与左侧回复卡片
    st.rerun()
