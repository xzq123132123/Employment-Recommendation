# -*- coding: utf-8 -*-
"""AI 学习问答：基于当前画像的对话式问答。"""
from __future__ import annotations

import html
import os
import uuid
from datetime import datetime

import streamlit as st

from compass.advisor import MAX_CONTEXT_TURNS, SUGGESTED_QUESTIONS, answer_question, stream_glm_answer
from compass.database import (
    append_advisor_messages,
    clear_advisor_messages,
    get_glm_api_key,
    is_database_configured,
    list_advisor_conversations,
    load_advisor_feedback,
    load_advisor_messages,
    save_advisor_feedback,
)
from compass.engine import profile_completeness, recommend_directions, summary_line
from compass.feedback import build_feedback_guidance
from compass.state import get_profile, save_profile
from compass.ui import hero, page_setup, sidebar_profile
from compass.user_memory import get_user_memories, memory_text, remember_preferences

page_setup("AI 学习问答", "💬")
sidebar_profile()

profile = get_profile()
recs = recommend_directions(profile)
top3 = recs[:3]
user_id = st.session_state.get("cc_user_id")
can_persist = bool(user_id and is_database_configured())

WELCOME_MESSAGE = {
    "role": "assistant",
    "content": "👋 你好，我是 Career Compass 的 AI 学习问答助手。\n\n我知道你的画像和就业方向推荐，并支持连续 10 轮上下文记忆。你可以直接问我：**我该先学什么？**、**这周怎么安排？**，或者让我比较两个方向。",
}

st.markdown(
    '<div class="cc-compact-head">'
    '<div class="cc-eyebrow">CAREER COMPASS · AI 学习问答</div>'
    '<h1>💬 AI 学习问答</h1>'
    '<p>结合你的画像和 300 个就业方向，支持连续 10 轮上下文记忆，回答「学什么、先学哪门、这周怎么排」。也可以说「我学过 Python」「我是本科」「我学完了《Python 程序设计》」，我会顺手更新画像。</p>'
    '<div class="cc-chip-row"><span class="cc-chip">💬 10 轮上下文记忆</span>'
    '<span class="cc-chip">✏️ 说一句就更新画像</span><span class="cc-chip">🎯 结合你的 Top 3 方向</span></div>'
    '</div>', unsafe_allow_html=True)

def _new_advisor_conversation_id() -> str:
    return f"conv-{uuid.uuid4().hex[:12]}"


def _guest_threads() -> list[dict]:
    return st.session_state.setdefault("advisor_guest_conversations", [])


def _advisor_conversations() -> list[dict]:
    """返回历史对话列表（登录用户查数据库，游客查当前会话）。"""
    if can_persist:
        try:
            return list_advisor_conversations(str(user_id))
        except Exception:
            return []
    return sorted([{"id": c["id"], "title": c["title"], "count": len(c.get("messages", [])),
                    "updated_at": c.get("updated_at", "")} for c in _guest_threads()],
                  key=lambda x: x["updated_at"], reverse=True)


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


if "advisor_current_conversation" not in st.session_state:
    _init_convs = _advisor_conversations()
    st.session_state["advisor_current_conversation"] = _init_convs[0]["id"] if _init_convs else None
    st.session_state.pop("advisor_messages", None)

if "advisor_messages" not in st.session_state:
    _init_cid = st.session_state.get("advisor_current_conversation")
    if can_persist and _init_cid:
        with st.spinner("加载历史对话…"):
            st.session_state["advisor_messages"] = [WELCOME_MESSAGE, *_load_advisor_conversation(_init_cid)]
    else:
        st.session_state["advisor_messages"] = [WELCOME_MESSAGE]

# 当前画像压成一行摘要条：把首屏空间留给对话
_top3_text = "　".join(f'{r["icon"]} {html.escape(r["name"])} {r["total_score"]:.0f}%' for r in top3)
st.markdown(
    '<div class="cc-advisor-strip">'
    f'<span class="cc-strip-label">🎓 当前画像</span><span>{html.escape(summary_line(profile))}</span>'
    f'<span class="cc-strip-top">🎯 Top3：{_top3_text}</span>'
    f'<span>画像完整度 {profile_completeness(profile)}%</span></div>',
    unsafe_allow_html=True,
)

_memory_items = get_user_memories(str(user_id) if user_id else None)
if _memory_items:
    _memory_preview = "；".join(str(m.get("content", "")) for m in _memory_items[:6] if m.get("content"))
    st.markdown(f'<div class="cc-memory-strip">🧠 <b>长期记忆</b>：{html.escape(_memory_preview)}'
                f'<span class="cc-muted">　在「账号设置 → 长期记忆」可增删</span></div>', unsafe_allow_html=True)

llm_hint = (
    f"支持最近 {MAX_CONTEXT_TURNS} 轮上下文；在数据库 app_settings 表或 Secrets 配置 GLM API Key 可启用大模型润色（发送消息时自动检测）。"
)
store_hint = (
    "💾 已登录：对话记录已自动保存到数据库，刷新或换设备登录会自动恢复。"
    if can_persist
    else "💾 游客模式：对话记录仅保存在当前浏览器会话，刷新或关闭页面后清空。"
)
st.caption(f"{llm_hint}　{store_hint}")
if st.session_state.get("advisor_llm_error"):
    st.warning("⚠️ 大模型调用失败，已用本地知识库回答：" + str(st.session_state["advisor_llm_error"]))

# 🗂️ 历史对话：紧凑的列表卡片，不占整块版面
_conv_list = _advisor_conversations()
_cur_cid = st.session_state.get("advisor_current_conversation")

# 反馈学习：读当前会话的 👍/👎，并保存（登录写数据库；游客写会话）
_feedback_by_idx: dict[int, dict] = {}
if _cur_cid:
    if can_persist:
        try:
            _fb_rows = load_advisor_feedback(str(user_id), str(_cur_cid))
        except Exception:
            _fb_rows = []
    else:
        _fb_rows = list(st.session_state.get("advisor_feedback_guest", {}).get(_cur_cid, {}).values())
    _feedback_by_idx = {int(r["message_index"]): r for r in _fb_rows}


def _store_feedback(i: int, rating: int, reason: str = "", question: str = "", answer_snippet: str = "") -> None:
    rec = {"message_index": int(i), "rating": int(rating), "reason": reason,
           "question": question, "answer_snippet": answer_snippet[:500]}
    _feedback_by_idx[int(i)] = rec
    if can_persist:
        try:
            save_advisor_feedback(str(user_id), str(_cur_cid), i, rating, reason, question, answer_snippet)
        except Exception:
            pass
    else:
        st.session_state.setdefault("advisor_feedback_guest", {}).setdefault(_cur_cid or "draft", {})[int(i)] = rec


def _feedback_controls(i: int) -> None:
    """在 assistant 回答下放 👍/👎；点踩后可填原因，供下一次回答学习。"""
    _cid_now = st.session_state.get("advisor_current_conversation") or _cur_cid or "draft"
    rec = _feedback_by_idx.get(i, {})
    current = int(rec.get("rating", 0)) or None
    val = st.feedback("thumbs", key=f"advisor_fb_{_cid_now}_{i}",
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
        reason = st.text_input("哪里答得不好？可选，会用于改进下一次回答", value=rec.get("reason", ""),
                               key=f"advisor_fb_reason_{_cid_now}_{i}")
        if reason and reason != rec.get("reason", ""):
            q = st.session_state.advisor_messages[i - 1].get("content", "") if i > 0 else ""
            ans = st.session_state.advisor_messages[i].get("content", "")
            _store_feedback(i, -1, reason, q, ans)


with st.container(border=True):
    _hc1, _hc2 = st.columns([4, 1.2])
    with _hc1:
        st.markdown("#### 🗂️ 历史对话")
        st.caption("点「打开」查看上次的对话内容；继续发消息会接在同一段对话里。")
    with _hc2:
        if st.button("➕ 新对话", key="advisor_new_conversation", width="stretch"):
            st.session_state["advisor_current_conversation"] = None
            st.session_state["advisor_messages"] = [WELCOME_MESSAGE]
            st.rerun()
    if _conv_list:
        for _conv in _conv_list[:5]:
            _is_cur = _conv["id"] == _cur_cid
            _lc, _mc, _bc = st.columns([5.5, 1.8, 1.1])
            with _lc:
                st.markdown(f"**{_conv['title']}**")
            with _mc:
                st.caption(f"{_conv.get('updated_at', '')} · {_conv['count']} 条")
            with _bc:
                if _is_cur:
                    st.markdown("✅ 当前")
                elif st.button("打开 →", key=f"advisor_hist_{_conv['id']}", width="stretch"):
                    st.session_state["advisor_current_conversation"] = _conv["id"]
                    st.session_state["advisor_messages"] = [WELCOME_MESSAGE, *_load_advisor_conversation(_conv["id"])]
                    st.rerun()
        if len(_conv_list) > 5:
            st.caption("仅展示最近 5 条对话")
    else:
        st.caption("还没有历史对话，发送第一条消息后会自动保存。")

clicked = None
# 空对话时，快捷问题充当欢迎引导；已有对话后折叠，把面积还给消息流
if len(st.session_state.advisor_messages) <= 1:
    st.markdown("#### 💡 你可以这样问")
    _quick_ctx = st.container()
else:
    _quick_ctx = st.expander("💡 快捷提问", expanded=False)
with _quick_ctx:
    for row_start in (0, 3):
        qcols = st.columns(3)
        for i, q in zip(range(row_start, min(row_start + 3, len(SUGGESTED_QUESTIONS))), SUGGESTED_QUESTIONS[row_start:row_start + 3]):
            with qcols[i - row_start]:
                if st.button(q, key=f"advisor_suggest_{i}", width="stretch"):
                    clicked = q

st.markdown("---")
st.markdown("### 💬 对话")
st.caption("每条回答下可点 👍 / 👎；点踩可写原因，系统会把反馈用于改进后续回答。")

# 历史对话
for _i, m in enumerate(st.session_state.advisor_messages):
    with st.chat_message(m["role"], avatar="🧭" if m["role"] == "assistant" else "🧑‍🎓"):
        st.markdown(m["content"])
        if m["role"] == "assistant" and _i > 0:
            _feedback_controls(_i)

_prefill = st.session_state.pop("advisor_prefill", None)
prompt = st.chat_input("输入你的问题，例如：我该先学什么？") or _prefill

# 同一轮内立即渲染用户气泡并开始流式回答：不做额外 st.rerun，避免发送前后 2–3 秒空白。
if prompt or clicked:
    text = prompt or clicked
    conv_id = st.session_state.get("advisor_current_conversation")
    if not conv_id:
        conv_id = _new_advisor_conversation_id()
        st.session_state["advisor_current_conversation"] = conv_id
    history = list(st.session_state.advisor_messages[1:])
    st.session_state.advisor_messages.append({"role": "user", "content": text})
    with st.chat_message("user", avatar="🧑‍🎓"):
        st.markdown(text)

    _new_prefs = remember_preferences(str(user_id) if can_persist else None, text)
    if _new_prefs:
        st.toast("🧠 已记住你的偏好：" + "；".join(_new_prefs))
    if can_persist:
        try:
            _all_fb = load_advisor_feedback(str(user_id), None, 200)
        except Exception:
            _all_fb = []
    else:
        _all_fb = [r for conv in st.session_state.get("advisor_feedback_guest", {}).values() for r in conv.values()]
    _fb_hint = build_feedback_guidance(_all_fb)
    _mem_text = memory_text(str(user_id) if can_persist else None)
    result = answer_question(text, get_profile(), history=history, use_llm=False,
                             feedback_hint=_fb_hint, memory_text=_mem_text)
    if result.get("changes"):
        save_profile(result["profile"])
    answer_text = result["answer"]

    with st.chat_message("assistant", avatar="🧭"):
        thinking = st.empty()
        thinking.markdown("🤔 **AI 正在思考…**")
        try:
            if get_glm_api_key():
                thinking.empty()
                streamed = st.write_stream(
                    stream_glm_answer(text, result["profile"], result["answer"], history=history)
                )
                if isinstance(streamed, str):
                    answer_text = streamed
                elif streamed is not None:
                    answer_text = "".join(str(x) for x in streamed)
            else:
                thinking.empty()
                st.markdown(answer_text)
        except Exception as e:
            thinking.empty()
            st.markdown(answer_text)
            st.session_state["advisor_llm_error"] = str(e)[:200]
        else:
            st.session_state.pop("advisor_llm_error", None)

    turn_messages = [
        {"role": "user", "content": text},
        {"role": "assistant", "content": answer_text},
    ]
    st.session_state.advisor_messages.append({"role": "assistant", "content": answer_text})
    _feedback_controls(len(st.session_state.advisor_messages) - 1)
    if can_persist:
        try:
            append_advisor_messages(str(user_id), turn_messages, conversation_id=conv_id)
        except Exception:
            pass
    else:
        _threads = _guest_threads()
        _rec = next((c for c in _threads if c["id"] == conv_id), None)
        _now = datetime.now().strftime("%m-%d %H:%M")
        if _rec is None:
            _threads.append({"id": conv_id, "title": text.strip().replace("\n", " ")[:28] or "未命名对话",
                             "created_at": _now, "updated_at": _now, "messages": list(st.session_state.advisor_messages[1:])})
        else:
            _rec["messages"] = list(st.session_state.advisor_messages[1:])
            _rec["updated_at"] = _now

if len(st.session_state.advisor_messages) > 1:
    if st.button("🗑️ 清空当前对话", key="advisor_clear"):
        _clear_cid = st.session_state.get("advisor_current_conversation")
        st.session_state.advisor_messages = [WELCOME_MESSAGE]
        st.session_state.pop("advisor_llm_error", None)
        if can_persist:
            try:
                clear_advisor_messages(str(user_id), conversation_id=_clear_cid)
            except Exception:
                pass
        else:
            _threads = _guest_threads()
            _threads[:] = [c for c in _threads if c["id"] != _clear_cid]
        st.rerun()
