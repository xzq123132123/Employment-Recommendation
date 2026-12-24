# -*- coding: utf-8 -*-
"""AI 学习顾问：基于当前画像的对话式问答。"""
from __future__ import annotations

import html
import os

import streamlit as st

from compass.advisor import MAX_CONTEXT_TURNS, SUGGESTED_QUESTIONS, answer_question, stream_glm_answer
from compass.database import (
    append_advisor_messages,
    clear_advisor_messages,
    get_glm_api_key,
    is_database_configured,
    load_advisor_messages,
)
from compass.engine import profile_completeness, recommend_directions, summary_line
from compass.state import get_profile, save_profile
from compass.ui import hero, page_setup, sidebar_profile

page_setup("AI 学习顾问", "💬")
sidebar_profile()

profile = get_profile()
recs = recommend_directions(profile)
top3 = recs[:3]
user_id = st.session_state.get("cc_user_id")
can_persist = bool(user_id and is_database_configured())

WELCOME_MESSAGE = {
    "role": "assistant",
    "content": "👋 你好，我是 Career Compass 的 AI 学习顾问。\n\n我知道你的画像和就业方向推荐，并支持连续 10 轮上下文记忆。你可以直接问我：**我该先学什么？**、**这周怎么安排？**，或者让我比较两个方向。",
}

hero(
    "CAREER COMPASS · AI 学习顾问",
    "你的专属 AI 学习顾问",
    "结合你的画像和 60 个就业方向，支持连续 10 轮上下文对话记忆，回答「学什么、先学哪门、这周怎么排」。也可以说「我学过 Python」「我是本科」「我学完了《Python 程序设计》」，我会顺手更新画像。",
    ["💬 10 轮上下文记忆", "✏️ 说一句就更新画像", "🎯 结合你的 Top 3 方向"],
)

if "advisor_messages" not in st.session_state:
    saved_msgs: list[dict] = []
    if can_persist:
        try:
            saved_msgs = load_advisor_messages(str(user_id))
        except Exception:
            saved_msgs = []
    st.session_state.advisor_messages = [WELCOME_MESSAGE, *saved_msgs]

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
    f"已检测到智谱 GLM API Key，将携带最近 {MAX_CONTEXT_TURNS} 轮对话上下文调用 GLM 润色回答。"
    if get_glm_api_key()
    else f"当前使用本地知识引擎（支持最近 {MAX_CONTEXT_TURNS} 轮追问上下文）；在数据库 app_settings 表或 Secrets 配置 GLM API Key 可启用大模型润色。"
)
store_hint = (
    "💾 已登录：对话记录已自动保存到数据库，刷新或换设备登录会自动恢复。"
    if can_persist
    else "💾 游客模式：对话记录仅保存在当前浏览器会话，刷新或关闭页面后清空。"
)
st.caption(f"{llm_hint}　{store_hint}")
if st.session_state.get("advisor_llm_error"):
    st.warning("⚠️ 大模型调用失败，已用本地知识库回答：" + str(st.session_state["advisor_llm_error"]))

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

prompt = st.chat_input("输入你的问题，例如：我该先学什么？")

# 先显示刚发出的用户消息，再在下一轮渲染“思考中”，避免用户消息和回答一起突然冒出。
if (prompt or clicked) and not st.session_state.get("advisor_pending"):
    text = prompt or clicked
    st.session_state.advisor_messages.append({"role": "user", "content": text})
    st.session_state["advisor_pending"] = text
    st.rerun()

pending = st.session_state.get("advisor_pending")
if pending:
    text = pending
    history = list(st.session_state.advisor_messages[1:-1])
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
            append_advisor_messages(str(user_id), turn_messages)
        except Exception:
            pass
    st.session_state.pop("advisor_pending", None)
    st.rerun()

if len(st.session_state.advisor_messages) > 1:
    if st.button("🗑️ 清空对话", key="advisor_clear"):
        st.session_state.advisor_messages = [WELCOME_MESSAGE]
        st.session_state.pop("advisor_llm_error", None)
        st.session_state.pop("advisor_pending", None)
        if can_persist:
            try:
                clear_advisor_messages(str(user_id))
            except Exception:
                pass
        st.rerun()
