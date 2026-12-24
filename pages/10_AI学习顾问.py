# -*- coding: utf-8 -*-
"""AI 学习顾问：基于当前画像的对话式问答。"""
from __future__ import annotations

import os

import streamlit as st

from compass.advisor import SUGGESTED_QUESTIONS, answer_question
from compass.engine import summary_line
from compass.state import get_profile, save_profile
from compass.ui import page_setup, sidebar_profile

page_setup("AI 学习顾问", "💬")
sidebar_profile()

profile = get_profile()
st.markdown("# 💬 AI 学习顾问")
st.caption("基于你的画像和 60 个就业方向，回答「学什么、先学哪门、这周怎么排」。也可以说「我学过 Python」「我是本科」「我学完了《Python 程序设计》」，我会顺手更新画像。")

if "advisor_messages" not in st.session_state:
    st.session_state.advisor_messages = [{
        "role": "assistant",
        "content": "你好，我是 Career Compass 的 AI 学习顾问 👋\n\n我知道你的画像和就业方向推荐。你可以直接问我：**我该先学什么？**、**这周怎么安排？**，或者让我比较两个方向。",
    }]

st.markdown(f"**当前画像**：{summary_line(profile)}")
st.caption("回答默认由本地学习知识引擎生成" + ("；已检测到 DEEPSEEK_API_KEY，会尝试用大模型润色。" if os.environ.get("DEEPSEEK_API_KEY") else "；设置环境变量 DEEPSEEK_API_KEY 可启用大模型润色。"))

# 快捷问题
st.markdown("##### 试试这些问题")
clicked = None
for row_start in (0, 3):
    qcols = st.columns(3)
    for i, q in zip(range(row_start, min(row_start + 3, len(SUGGESTED_QUESTIONS))), SUGGESTED_QUESTIONS[row_start:row_start + 3]):
        with qcols[i - row_start]:
            if st.button(q, key=f"advisor_suggest_{i}", width="stretch"):
                clicked = q

# 历史对话
for m in st.session_state.advisor_messages:
    with st.chat_message(m["role"]):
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
