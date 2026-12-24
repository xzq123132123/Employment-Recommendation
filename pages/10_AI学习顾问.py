# -*- coding: utf-8 -*-
"""AI 学习顾问：基于当前画像的对话式问答。"""
from __future__ import annotations

import html
import os

import streamlit as st

from compass.advisor import SUGGESTED_QUESTIONS, answer_question
from compass.database import get_deepseek_api_key
from compass.engine import profile_completeness, recommend_directions, summary_line
from compass.state import get_profile, save_profile
from compass.ui import hero, page_setup, sidebar_profile

page_setup("AI 学习顾问", "💬")
sidebar_profile()

profile = get_profile()
recs = recommend_directions(profile)
top3 = recs[:3]

hero(
    "CAREER COMPASS · AI 学习顾问",
    "你的专属 AI 学习顾问",
    "结合你的画像和 60 个就业方向，回答「学什么、先学哪门、这周怎么排」。也可以说「我学过 Python」「我是本科」「我学完了《Python 程序设计》」，我会顺手更新画像。",
    ["💬 对话式问答", "✏️ 说一句就更新画像", "🎯 结合你的 Top 3 方向"],
)

if "advisor_messages" not in st.session_state:
    st.session_state.advisor_messages = [{
        "role": "assistant",
        "content": "👋 你好，我是 Career Compass 的 AI 学习顾问。\n\n我知道你的画像和就业方向推荐。你可以直接问我：**我该先学什么？**、**这周怎么安排？**，或者让我比较两个方向。",
    }]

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

st.caption("回答默认由本地学习知识引擎生成" + ("；已检测到 DeepSeek API Key，会尝试用大模型润色。" if get_deepseek_api_key() else "；在数据库 app_settings 表（或 Streamlit Secrets）配置 DeepSeek API Key 可启用大模型润色。"))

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

if prompt or clicked:
    text = prompt or clicked
    st.session_state.advisor_messages.append({"role": "user", "content": text})
    result = answer_question(text, get_profile())
    if result.get("changes"):
        save_profile(result["profile"])
    st.session_state.advisor_messages.append({"role": "assistant", "content": result["answer"]})
    st.rerun()

if len(st.session_state.advisor_messages) > 1:
    if st.button("🗑️ 清空对话", key="advisor_clear"):
        st.session_state.advisor_messages = st.session_state.advisor_messages[:1]
        st.rerun()
