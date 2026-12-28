# -*- coding: utf-8 -*-
"""学习路线：按阶段展示一个就业方向的课程路线与下一步建议。"""
from __future__ import annotations

import math

import pandas as pd
import streamlit as st

from compass.data import course_by_id, direction_by_id
from compass.engine import (
    STAGE_META,
    build_learning_plan,
    match_level,
    next_courses,
    recommend_directions,
    roadmap_by_stage,
)
from compass.progress import record_completion
from compass.state import get_profile, get_selected_direction, save_profile, set_selected_direction
from compass.ui import compact_header, page_setup, sidebar_profile

st.session_state["cc_flow_route_viewed"] = True
page_setup("学习路线", "🗺️")
sidebar_profile()

profile = get_profile()
results = recommend_directions(profile)
ordered_ids = [r["id"] for r in results]
saved = get_selected_direction()
default_id = saved if saved in ordered_ids else ordered_ids[0]

compact_header("CAREER COMPASS · 学习路线", "🗺️ 学习路线",
               "选一个就业方向，看看从基础到求职的完整课程地图。已学过的课会自动打勾。",
               ["🧭 四阶段课程地图", "✅ 已学课程自动打勾"])

option_labels = {r["id"]: f"{r['icon']} {r['name']} · 匹配 {r['total_score']:.0f}%" for r in results}
sel = st.selectbox("选择要查看的就业方向", options=ordered_ids, index=ordered_ids.index(default_id),
                   format_func=lambda x: option_labels[x], key="route_direction_select")
if sel != saved:
    set_selected_direction(sel)
    if saved is not None:
        st.session_state["cc_flow_direction_chosen"] = True
sid = sel
direction = direction_by_id(sid)
result = next(r for r in results if r["id"] == sid)

with st.container(border=True):
    h1, h2 = st.columns([4, 1])
    with h1:
        st.markdown(f"## {direction['icon']} {direction['name']}")
        st.markdown(f"*{direction['tagline']}*")
        st.write(direction["description"])
        st.markdown(f"**类别**：{direction['category']}　**最低学历**：{direction['min_education']}")
        st.markdown(f"**典型岗位**：{' / '.join(direction['entry_roles'])}")
    with h2:
        st.markdown(f'<div style="text-align:center"><div class="cc-score-label">你的匹配度</div><div class="cc-score-big">{result["total_score"]:.0f}%</div><div class="cc-pill">{match_level(result["total_score"])}</div></div>', unsafe_allow_html=True)

all_courses = [c for c in roadmap_by_stage(sid).values() for c in c]
learned = set(profile.get("learned_courses", []))
done = [c for c in all_courses if c["id"] in learned]
total_hours = sum(c.get("hours", 0) for c in all_courses)
pending_hours = sum(c.get("hours", 0) for c in all_courses if c["id"] not in learned)
weekly = int(profile.get("weekly_hours", 10) or 10)

m = st.columns(5)
m[0].metric("路线课程", f"{len(all_courses)} 门")
m[1].metric("已学", f"{len(done)} 门")
m[2].metric("总学时", f"{total_hours} h")
m[3].metric("剩余学时", f"{pending_hours} h")
m[4].metric("预计完成", f"{math.ceil(pending_hours / max(weekly,1))} 周")
st.progress((len(done) / len(all_courses)) if all_courses else 0)
st.caption(f"按每周 {weekly} 小时估算；已学 {len(done)}/{len(all_courses)} 门。可在「个人画像」里更新已学课程。")

st.markdown("### 🚀 下一步学什么")
st.caption("推荐顺序：先修已满足 → 覆盖缺口技能更多 → 阶段更早 → 学时更短（点「学习规划」看按周排期）。")
nxt = next_courses(profile, sid, 4)
if not nxt:
    st.success("🎉 这个方向的课程你都已经学过了！去试试项目实战或换个更高阶的方向吧。")
else:
    for c in nxt:
        c1, c2 = st.columns([5, 1])
        with c1:
            st.markdown(
                f'<div class="cc-course"><b>{c["name"]}</b>　<span class="cc-pill">{STAGE_META.get(c["stage"], {}).get("name", "")}</span>'
                f'<div class="cc-course-meta">⏱ {c.get("hours", 0)} 学时 · {c.get("level", "")} · 技能：{"、".join(c.get("skills", []))}</div>'
                f'<div class="cc-course-meta">{c.get("summary", "")}　{ "📖 有完整学习包" if c.get("content_status") == "full" else "📄 仅简介（大纲待完善）"}</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            if st.button("✅ 标记已学", key=f"next_mark_{c['id']}"):
                p = get_profile()
                p["learned_courses"] = sorted(set(p.get("learned_courses", [])) | {c["id"]})
                save_profile(p)
                record_completion(c["id"])
                st.success(f"已标记《{c['name']}》为已学")
                st.rerun()

st.markdown("### 🗺️ 四阶段课程路线")
stage_tabs = st.tabs([f"{STAGE_META[i]['icon']} {i} · {STAGE_META[i]['name']}" for i in (1, 2, 3, 4)])
for stage_no, tab in zip((1, 2, 3, 4), stage_tabs):
    with tab:
        st.caption(STAGE_META[stage_no]["desc"])
        cs = roadmap_by_stage(sid).get(stage_no, [])
        if not cs:
            st.info("暂无该阶段课程")
            continue
        for c in cs:
            is_done = c["id"] in learned
            badge = '<span class="cc-pill cc-pill--green">✅ 已学</span>' if is_done else '<span class="cc-pill cc-pill--slate">待学</span>'
            prereq_names = "、".join(course_by_id(x)["name"] for x in c.get("prereq", []) if course_by_id(x)) or "无"
            st.markdown(
                f'<div class="cc-course"><b>{c["name"]}</b>　{badge}'
                f'<div class="cc-course-meta">⏱ {c.get("hours", 0)} 学时 · {c.get("level", "")} · 先修：{prereq_names}</div>'
                f'<div class="cc-course-meta">{c.get("summary", "")} · 覆盖技能：{"、".join(c.get("skills", []))} · { "📖 完整学习包" if c.get("content_status") == "full" else "📄 仅简介（大纲待完善）"}</div></div>',
                unsafe_allow_html=True,
            )
            if not is_done:
                if st.button(f"标记《{c['name']}》已学", key=f"mark_{c['id']}"):
                    p = get_profile()
                    p["learned_courses"] = sorted(set(p.get("learned_courses", [])) | {c["id"]})
                    save_profile(p)
                    record_completion(c["id"])
                    st.success(f"已标记《{c['name']}》为已学")
                    st.rerun()

st.markdown("---")
plan = build_learning_plan(profile, sid)
if plan["rows"]:
    df_plan = pd.DataFrame(plan["rows"])[["week_range", "course", "stage_name", "hours"]]
    df_plan.columns = ["周次", "课程", "阶段", "学时"]
    st.download_button("⬇️ 下载这份学习路线 CSV", data=df_plan.to_csv(index=False).encode("utf-8-sig"), file_name=f"career_compass_route_{sid}.csv", mime="text/csv")
st.page_link("pages/6_学习计划.py", label="🗓️ 用这个方向生成周学习计划 →")
