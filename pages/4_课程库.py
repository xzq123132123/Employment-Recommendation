# -*- coding: utf-8 -*-
"""课程库：搜索、筛选 1600 门 Career Compass 精选课程。"""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from compass.data import all_skill_names, course_by_id, direction_by_id, load_courses, load_directions, major_by_id
from compass.engine import STAGE_META
from compass.progress import record_completion
from compass.state import get_profile, save_profile
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("课程库", "📚")
sidebar_profile()
profile = get_profile()
courses = load_courses()
directions = load_directions()

compact_header("CAREER COMPASS · 课程库", "📚 课程库",
               "按方向、阶段、难度和关键词筛选 1600 门精选课程；点课程详情里的「让 AI 详细介绍」可一键交给智能体深度拆解。",
               [f"📚 {len(courses)} 门课程", f"🎯 {len(directions)} 个就业方向", "📖 含核心学习包"])

levels = sorted({c.get("level", "") for c in courses})
search_col, dcol = st.columns([2, 1])
with search_col:
    q = st.text_input("🔍 搜索课程名 / 技能（例如：Python、RAG、数据分析）", placeholder="输入关键词…")
with dcol:
    cur_dir = st.selectbox("方向", ["全部"] + [d["name"] for d in directions], index=0)

stage_col, lvl_col, sort_col = st.columns(3)
with stage_col:
    stage = st.selectbox("阶段", ["全部", "1 · 基础奠基", "2 · 核心进阶", "3 · 项目实战", "4 · 求职冲刺"])
with lvl_col:
    level = st.selectbox("难度", ["全部"] + levels)
with sort_col:
    sort_by = st.selectbox("排序", ["按阶段", "学时从少到多", "学时从多到少"])

q_low = q.strip().lower()
want_dir_id = next((d["id"] for d in directions if d["name"] == cur_dir), None) if cur_dir != "全部" else None
want_stage = int(stage[0]) if stage != "全部" else None

filtered = []
for c in courses:
    if want_dir_id is not None and want_dir_id not in c.get("directions", []):
        continue
    if want_stage is not None and c.get("stage") != want_stage:
        continue
    if level != "全部" and c.get("level") != level:
        continue
    if q_low:
        hay = (c["name"] + " " + c.get("summary", "") + " " + c.get("brief", "") + " " + " ".join(c.get("skills", [])) + " " + " ".join(
            direction_by_id(d)["name"] for d in c.get("directions", []) if direction_by_id(d))).lower()
        if q_low not in hay:
            continue
    filtered.append(c)

if sort_by == "学时从少到多":
    filtered.sort(key=lambda c: c.get("hours", 0))
elif sort_by == "学时从多到少":
    filtered.sort(key=lambda c: -c.get("hours", 0))
else:
    filtered.sort(key=lambda c: (c.get("stage", 9), c.get("hours", 0)))

c1, c2, c3 = st.columns(3)
c1.metric("筛选结果", f"{len(filtered)} / {len(courses)} 门")
c2.metric("涉及方向", f"{len({d for c in filtered for d in c.get('directions', []) if direction_by_id(d)})} 个")
c3.metric("筛选总学时", f"{sum(c.get('hours', 0) for c in filtered)} h")

if not filtered:
    st.info("没有符合条件的课程，换个关键词试试。")
else:
    page_size = 12
    total_pages = max(1, (len(filtered) + page_size - 1) // page_size)
    if "course_page_num" not in st.session_state:
        st.session_state["course_page_num"] = 1
    if int(st.session_state.get("course_page_num", 1)) > total_pages:
        st.session_state["course_page_num"] = 1
    pc1, pc2 = st.columns([4, 1])
    with pc1:
        st.caption(f"🎯 找到 {len(filtered)} 门课 · 卡片列表每页 {page_size} 门，点「查看详情 →」看完整学习包")
    with pc2:
        page_no = st.number_input("页码", min_value=1, max_value=total_pages, step=1,
                                  key="course_page_num", label_visibility="collapsed")
    page_items = filtered[(page_no - 1) * page_size: page_no * page_size]
    for c in page_items:
        dir_names = [direction_by_id(d)["name"] for d in c.get("directions", []) if direction_by_id(d)]
        stage_name = STAGE_META.get(c.get("stage", 2), {}).get("name", "")
        full_badge = '<span class="cc-course-badge cc-course-badge--full">📖 完整学习包</span>' if c.get("content_status") == "full" else ""
        dir_summary = (
            f'　·　方向：{html.escape("、".join(dir_names[:3]))}' + (f' 等{len(dir_names)}个' if len(dir_names) > 3 else '')
            if dir_names
            else ''
        )
        with st.container(border=True):
            lcol, rcol = st.columns([5.6, 1])
            with lcol:
                st.markdown(
                    f'<div class="cc-course-title">📚 {html.escape(c["name"])}</div>'
                    f'<div class="cc-course-badges"><span class="cc-course-badge cc-course-badge--stage">{html.escape(stage_name)}</span>'
                    f'<span class="cc-course-badge">难度 {html.escape(str(c.get("level", "")))}</span>'
                    f'<span class="cc-course-badge">{c.get("hours", 0)} 学时</span>{full_badge}</div>'
                    f'<div class="cc-course-desc">{html.escape(str(c.get("summary", "") or c.get("brief", ""))[:150])}</div>'
                    f'<div class="cc-muted" style="font-size:.78rem;margin-top:4px">覆盖：{html.escape("、".join(c.get("skills", [])[:5]))}{dir_summary}</div>',
                    unsafe_allow_html=True,
                )
            with rcol:
                if st.button("查看详情 →", key=f"course_card_{c['id']}", width="stretch"):
                    st.session_state["course_detail_select"] = c["id"]
                    st.rerun()
    st.caption(f"第 {page_no} / {total_pages} 页")

    st.markdown("### 📖 课程详情")
    detail_options = [c["id"] for c in filtered]
    if st.session_state.get("course_detail_select") not in detail_options:
        st.session_state["course_detail_select"] = detail_options[0]
    picked = st.selectbox("选一门课看详情", options=detail_options,
                          format_func=lambda x: f'{course_by_id(x)["name"]} · {course_by_id(x)["hours"]}学时',
                          key="course_detail_select")
    c = course_by_id(picked)
    with st.container(border=True):
        st.markdown(f"#### {c['name']}")
        st.write(c.get("brief", c.get("summary", "")))
        if st.session_state.get("cc_user_id"):
            if st.button("🤖 让 AI 智能体详细介绍这门课", key="course_ask_ai", width="stretch"):
                st.session_state["advisor_prefill"] = (
                    f"请详细介绍《{c['name']}》这门课：它主要讲什么、核心知识点有哪些、应该怎么学？"
                )
                st.switch_page("pages/10_AI学习顾问.py")
        else:
            st.button("🔒 登录后可用 AI 智能体深度讲解这门课", key="course_ask_ai_guest", disabled=True, width="stretch")
        if c.get("content_status") == "full":
            _pack = c.get("learning_pack", {})
            st.markdown("##### 🎯 学完能做什么")
            st.write(_pack.get("objective", ""))
            _key_content = _pack.get("key_content", [])
            if _key_content:
                st.markdown("##### 📌 核心知识点（先学这些）")
                for _i, _k in enumerate(_key_content, 1):
                    st.markdown(f"**{_i}. {_k.get('topic', '')}**")
                    st.write(_k.get("content", ""))
                st.caption("以上是学习包给的重点提纲，不是完整讲义；具体讲解、例题和视频请按下面关键词自己搜。")
            st.markdown("##### 🗺️ 章节顺序")
            for _i, _step in enumerate(_pack.get("outline", []), 1):
                st.markdown(f"**{_i}. {_step.get('title', '')}** · {_step.get('minutes', 0)} 分钟　" + "；".join(_step.get("points", [])))
            st.markdown("##### 🛠️ 动手任务")
            st.write(_pack.get("practice", ""))
            st.markdown("##### ✅ 自测 / 验收标准")
            for _a in _pack.get("assessment", []):
                st.markdown(f"- {_a}")
            st.markdown("##### 🔎 自己去搜：关键词")
            _kw = _pack.get("search_keywords", [])
            if _kw:
                st.markdown(" · ".join(f"`{_x}`" for _x in _kw))
            st.markdown("##### 🔗 参考起点（可选）")
            for _r in _pack.get("resources", []):
                st.markdown(f"- [{_r.get('title', '')}]({_r.get('url', '')}) · {_r.get('type', '')}")
        else:
            st.info("📝 这门课有简单介绍。想看更详细的讲解，点上方「🤖 让 AI 学习问答详细介绍这门课」。")
        st.markdown(f"**阶段**：{STAGE_META.get(c.get('stage', 2), {}).get('name', '')}　**难度**：{c.get('level', '')}　**学时**：{c.get('hours', 0)} h")
        st.markdown(f"**覆盖技能**：{'、'.join(c.get('skills', []))}")
        st.markdown(f"**适合方向**：{'、'.join(direction_by_id(d)['name'] for d in c.get('directions', []) if direction_by_id(d))}")
        prereq = c.get("prereq", [])
        st.markdown(f"**先修课程**：{'、'.join(course_by_id(x)['name'] for x in prereq if course_by_id(x)) or '无'}")
        is_done = c["id"] in profile.get("learned_courses", [])
        if is_done:
            st.success("✅ 你已把这门课标记为已学")
        elif st.button(f"✅ 把我标记为已学《{c['name']}》", key="course_mark"):
            p = get_profile()
            p["learned_courses"] = sorted(set(p.get("learned_courses", [])) | {c["id"]})
            save_profile(p)
            record_completion(c["id"])
            st.success(f"已标记《{c['name']}》为已学")
            st.rerun()
    st.caption("「学时」为建议投入时间的粗估，不是课时硬性标准。")

st.markdown("---")
st.caption(f"课程库共 {len(courses)} 门课，覆盖 {len(all_skill_names())} 项技能、{len(directions)} 个就业方向。")
