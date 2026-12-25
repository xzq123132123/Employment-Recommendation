# -*- coding: utf-8 -*-
"""课程库：搜索、筛选 1600 门 Career Compass 精选课程。"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from compass.data import all_skill_names, course_by_id, direction_by_id, load_courses, load_directions, major_by_id
from compass.engine import STAGE_META
from compass.state import get_profile, save_profile
from compass.ui import page_setup, sidebar_profile

page_setup("课程库", "📚")
sidebar_profile()
profile = get_profile()
courses = load_courses()
directions = load_directions()

st.markdown("# 📚 课程库")
st.caption("按方向、阶段、难度和关键词筛选课程。先看「✅ 有完整学习包」的课：有学习目标、核心知识点、练习、自测和搜索关键词。")

_full_n = sum(1 for c in courses if c.get("content_status") == "full")
_summary_n = sum(1 for c in courses if c.get("content_status") == "summary_only")
_placeholder_n = sum(1 for c in courses if c.get("content_status") == "placeholder")
st.info(f"📌 内容状态说明：{_full_n} 门有完整学习包；{_summary_n} 门只有课程简介；{_placeholder_n} 门是待完善的占位目录，**不建议当课程学**。")

levels = sorted({c.get("level", "") for c in courses})
search_col, dcol = st.columns([2, 1])
with search_col:
    q = st.text_input("🔍 搜索课程名 / 技能（例如：Python、RAG、数据分析）", placeholder="输入关键词…")
with dcol:
    cur_dir = st.selectbox("方向", ["全部"] + [d["name"] for d in directions], index=0)

stage_col, lvl_col, status_col, sort_col = st.columns(4)
with stage_col:
    stage = st.selectbox("阶段", ["全部", "1 · 基础奠基", "2 · 核心进阶", "3 · 项目实战", "4 · 求职冲刺"])
with lvl_col:
    level = st.selectbox("难度", ["全部"] + levels)
with status_col:
    status_label = st.selectbox("内容状态", ["✅ 有完整学习包", "📄 仅有简介", "⚠️ 待完善", "全部"], index=0)
with sort_col:
    sort_by = st.selectbox("排序", ["按阶段", "学时从少到多", "学时从多到少"])

_status_value = {"✅ 有完整学习包": "full", "📄 仅有简介": "summary_only", "⚠️ 待完善": "placeholder"}.get(status_label)

filtered = []
for c in courses:
    hay = (c["name"] + " " + c.get("summary", "") + " " + " ".join(c.get("skills", [])) + " " + " ".join(
        direction_by_id(d)["name"] for d in c.get("directions", []) if direction_by_id(d))).lower()
    if q and q.lower() not in hay:
        continue
    if cur_dir != "全部":
        want = next(d["id"] for d in directions if d["name"] == cur_dir)
        if want not in c.get("directions", []):
            continue
    if stage != "全部" and c.get("stage") != int(stage[0]):
        continue
    if level != "全部" and c.get("level") != level:
        continue
    if _status_value and c.get("content_status") != _status_value:
        continue
    filtered.append(c)

if sort_by == "学时从少到多":
    filtered.sort(key=lambda c: c.get("hours", 0))
elif sort_by == "学时从多到少":
    filtered.sort(key=lambda c: -c.get("hours", 0))
else:
    filtered.sort(key=lambda c: (c.get("stage", 9), c.get("hours", 0)))

c1, c2, c3, c4 = st.columns(4)
c1.metric("筛选结果", f"{len(filtered)} / {len(courses)} 门")
c2.metric("涉及方向", f"{len({d for c in filtered for d in c.get('directions', []) if direction_by_id(d)})} 个")
c3.metric("筛选总学时", f"{sum(c.get('hours', 0) for c in filtered)} h")
c4.metric("有完整学习包", f"{sum(1 for c in filtered if c.get('content_status') == 'full')} 门")

_status_name = {"full": "✅ 有完整学习包", "summary_only": "📄 仅有简介", "placeholder": "⚠️ 待完善"}

if not filtered:
    st.info("没有符合条件的课程，换个关键词试试。")
else:
    rows = []
    for c in filtered:
        dir_names = [direction_by_id(d)["name"] for d in c.get("directions", []) if direction_by_id(d)]
        rows.append({
            "课程": c["name"], "阶段": STAGE_META.get(c.get("stage", 2), {}).get("name", ""),
            "难度": c.get("level", ""), "学时": c.get("hours", 0),
            "覆盖技能": "、".join(c.get("skills", [])),
            "适合方向": "、".join(dir_names[:3]) + (f" 等{len(dir_names)}个" if len(dir_names) > 3 else ""),
            "内容状态": _status_name.get(c.get("content_status"), "📄 仅有简介"),
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, height=480,
                 column_config={"覆盖技能": st.column_config.TextColumn(width="medium"),
                                "适合方向": st.column_config.TextColumn(width="large")})

    st.markdown("### 📖 课程详情")
    detail_options = [c["id"] for c in filtered]
    picked = st.selectbox("选一门课看详情", options=detail_options,
                          format_func=lambda x: f'{course_by_id(x)["name"]} · {course_by_id(x)["hours"]}学时')
    c = course_by_id(picked)
    with st.container(border=True):
        st.markdown(f"#### {c['name']}")
        st.write(c.get("summary", ""))
        if c.get("content_status") != "full":
            st.warning("⚠️ 这门课目前只有课程名/技能标签和一句简介，没有完整学习内容，不建议当课程学。请先在内容状态里选「✅ 有完整学习包」的课。")
        else:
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
            st.success(f"已标记《{c['name']}》为已学")
            st.rerun()
    st.caption("「学时」为建议投入时间的粗估，不是课时硬性标准。")

st.markdown("---")
st.caption(f"课程库共 {len(courses)} 门课，覆盖 {len(all_skill_names())} 项技能、{len(directions)} 个就业方向。")
