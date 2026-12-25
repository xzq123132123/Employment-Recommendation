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
    load_advisor_messages,
)
from compass.engine import profile_completeness, recommend_directions, summary_line
from compass.state import get_profile, save_profile
from compass.ui import hero, page_setup, sidebar_profile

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

hero(
    "CAREER COMPASS · AI 学习问答",
    "你的 AI 学习问答助手",
    "结合你的画像和 300 个就业方向，支持连续 10 轮上下文对话记忆，回答「学什么、先学哪门、这周怎么排」。也可以说「我学过 Python」「我是本科」「我学完了《Python 程序设计》」，我会顺手更新画像。",
    ["💬 10 轮上下文记忆", "✏️ 说一句就更新画像", "🎯 结合你的 Top 3 方向"],
)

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

# 画像 / 顾问能力提示卡
c1, c2 = st.columns([1.1, 1.9])
with c1:
    top_html = "".join(
        f'<div style="margin-top:4px">{r["icon"]} {html.escape(r["name"])} <span class="cc-muted">{r["total_score"]:.0f}%</span></div>'
        for r in top3
    )
    st.markdown(
        f'<div class="cc-advisor-context"><div class="cc-advisor-context-title">🎓 当前画像</div>'
        f'<div class="cc-muted">{html.escape(summary_line(profile))}</div>'
        f'<div style="margin-top:8px"><b>Top 3 方向</b>{top_html}</div>'
        f'<div class="cc-muted" style="margin-top:6px">画像完整度 {profile_completeness(profile)}%</div></div>',
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        '<div class="cc-advisor-tips"><div class="cc-advisor-context-title">💡 你可以这样问</div>'
        '<ul>'
        '<li>“我该先学什么？”——按你的第 1 推荐方向推荐下一门课</li>'
        '<li>“这周怎么安排？”——按每周时间排一份周计划</li>'
        '<li>“还缺哪些技能？”——列出你的核心技能缺口</li>'
        '<li>“后端开发和大模型应用开发哪个更适合我？”——并排比较两个方向</li>'
        '</ul></div>',
        unsafe_allow_html=True,
    )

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

# 快捷问题
st.markdown("#### ⚡ 快捷提问")
clicked = None
for row_start in (0, 3):
    qcols = st.columns(3)
    for i, q in zip(range(row_start, min(row_start + 3, len(SUGGESTED_QUESTIONS))), SUGGESTED_QUESTIONS[row_start:row_start + 3]):
        with qcols[i - row_start]:
            if st.button(q, key=f"advisor_suggest_{i}", width="stretch"):
                clicked = q

st.markdown("---")
st.markdown("### 💬 对话")

# 历史对话
for m in st.session_state.advisor_messages:
    with st.chat_message(m["role"], avatar="🧭" if m["role"] == "assistant" else "🧑‍🎓"):
        st.markdown(m["content"])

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

    result = answer_question(text, get_profile(), history=history, use_llm=False)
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
