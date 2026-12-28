# -*- coding: utf-8 -*-
"""学习打卡：记录学习进度、连续打卡和阶段里程碑。"""
from __future__ import annotations

import html
import pandas as pd
import streamlit as st
from datetime import date, timedelta

from compass.data import course_by_id, direction_by_id, load_courses
from compass.database import is_database_configured, load_goal_record, save_goal_record
from compass.engine import STAGE_META, build_learning_plan, match_level, next_courses, recommend_directions, roadmap_by_stage
from compass.goal_agent import auto_review_after_checkin
from compass.progress import get_stats, load_progress, record_checkin, record_completion
from compass.state import get_profile, get_selected_direction, save_profile
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("学习打卡", "✅")
sidebar_profile()

profile = get_profile()
recs = recommend_directions(profile)
top = recs[0]
sid = get_selected_direction() or top["id"]
direction = direction_by_id(sid)
progress = load_progress()
stats = get_stats(progress)

if "checkin_flash" in st.session_state:
    st.success(st.session_state.pop("checkin_flash"))

compact_header("CAREER COMPASS · 学习打卡", "✅ 学习打卡",
               "日常学习记时长打卡，学完整门课后单独确认「我已学完」：画像、方向匹配度、学习路线和目标复盘会同步更新。",
               ["🔥 连续打卡", "🗓️ 最近 7 天", "📈 进度实时更新"])

m1, m2, m3, m4 = st.columns(4)
m1.metric("连续打卡", f"{stats['streak']} 天")
m2.metric("累计打卡", f"{stats['total_checkins']} 次")
m3.metric("累计投入", f"{stats['total_minutes']} 分钟")
m4.metric("已学课程", f"{len(profile.get('learned_courses', []))} 门")

st.markdown("### 🗓️ 最近 7 天")
_week_html = "".join(
    f'<div class="cc-week-dot {"cc-week-dot--on" if d["checked"] else ""}">'
    f'<div>{d["label"]}</div><b>{"✅" if d["checked"] else "·"}</b></div>'
    for d in stats["last7"]
)
st.markdown(f'<div class="cc-week-dots">{_week_html}</div>', unsafe_allow_html=True)

# 30 天打卡热力图（GitHub 风格）
st.markdown("### 🌡️ 最近 30 天打卡热力图")
_checkin_day = {}
for _c in progress.get("checkins", []):
    try:
        _d = date.fromisoformat(str(_c.get("date", ""))[:10])
        _checkin_day[_d] = _checkin_day.get(_d, 0) + int(_c.get("minutes", 0) or 0)
    except Exception:
        pass
_days = [date.today() - timedelta(days=i) for i in range(29, -1, -1)]
_cells = []
for _d in _days:
    _m = _checkin_day.get(_d, 0)
    _lvl = "0" if not _m else ("1" if _m < 30 else ("2" if _m < 60 else "3"))
    _tip = f"{_d.isoformat()}：{_m} 分钟" if _m else _d.isoformat()
    _cells.append(f'<div class="cc-heat-cell cc-heat-{_lvl}" title="{_tip}"></div>')
st.markdown('<div class="cc-heat-grid">' + "".join(_cells) + '</div>'
            '<div class="cc-heat-legend">少 <span class="cc-heat-cell cc-heat-0"></span><span class="cc-heat-cell cc-heat-1"></span>'
            '<span class="cc-heat-cell cc-heat-2"></span><span class="cc-heat-cell cc-heat-3"></span> 多（按当天分钟数）</div>',
            unsafe_allow_html=True)

st.markdown("---")
st.markdown("### ✍️ 今日打卡")
all_courses = load_courses()
all_courses_by_id = {c["id"]: c for c in all_courses}
course_ids = [c["id"] for c in all_courses]
suggested = next_courses(profile, sid, 100)
missing_skill_set = set(top.get("missing_skills", []))
good_default = [c for c in suggested if set(c.get("skills", [])) & missing_skill_set]
default_course = good_default[0]["id"] if good_default else (suggested[0]["id"] if suggested else next((c["id"] for c in all_courses if c["id"] not in profile.get("learned_courses", [])), course_ids[0]))

with st.form("checkin_form", border=True):
    c1, c2, c3 = st.columns([2, 1, 2])
    with c1:
        cid = st.selectbox("今天学了哪门课", options=course_ids, index=course_ids.index(default_course),
                           format_func=lambda x: f'{all_courses_by_id[x]["name"]} · {STAGE_META.get(all_courses_by_id[x].get("stage",2),{}).get("name","")}',
                           key="checkin_course")
    with c2:
        minutes = st.number_input("学习分钟", 1, 600, 30, step=5)
    with c3:
        note = st.text_input("今日感想（可选）", placeholder="例如：学完了列表和字典…")
    submitted = st.form_submit_button("✅ 记录学习打卡", type="primary", width="stretch")

if submitted:
    new_progress = record_checkin(cid, minutes=minutes, note=note)
    flash = (
        f"✅ 打卡成功！《{all_courses_by_id[cid]['name']}》+{minutes} 分钟已记录。"
        "学习打卡只记时长，不会改变「已学课程」；学完整门课请用下方「学完这门课」确认。"
    )
    # 打卡是 Agent 的观察信号：自动复盘 → 落后则自动重排，不需要用户再点按钮。
    goal_state = st.session_state.get("goal_agent")
    uid = st.session_state.get("cc_user_id")
    if goal_state is None and uid and is_database_configured():
        try:
            goal_state = load_goal_record(str(uid))
        except Exception:
            goal_state = None
    if goal_state and goal_state.get("status") == "active":
        auto = auto_review_after_checkin(goal_state, profile, new_progress)
        st.session_state["goal_agent"] = auto["goal"]
        if uid and is_database_configured():
            try:
                save_goal_record(str(uid), auto["goal"])
            except Exception:
                pass
        if auto.get("message"):
            flash += "\n\n" + auto["message"]
            st.session_state["_goal_flash_text"] = auto["message"]
            st.session_state["goal_flash"] = True
    st.session_state["checkin_flash"] = flash
    st.rerun()

st.markdown("### 🏁 学完这门课？单独确认")
st.caption("打卡只记录学习时长。真正学完整门课后，在这里确认，「已学课程」和方向匹配度才会更新。")
if cid in set(profile.get("learned_courses", [])):
    st.success(f"✅ 《{all_courses_by_id[cid]['name']}》已经在你的「已学课程」里")
elif st.button(f"🏁 我已学完《{all_courses_by_id[cid]['name']}》", key="complete_course_btn", type="primary", width="stretch"):
    target_before = next((r for r in recs if r["id"] == sid), recs[0])
    before = target_before["total_score"]
    newp = dict(profile)
    newp["learned_courses"] = sorted(set(profile.get("learned_courses", [])) | {cid})
    save_profile(newp)
    new_progress = record_completion(cid)
    after_recs = recommend_directions(newp)
    target_after = next((r for r in after_recs if r["id"] == target_before["id"]), after_recs[0])
    after = target_after["total_score"]
    flash = (
        f"🏁 《{all_courses_by_id[cid]['name']}》已标记为已学！"
        f"「{target_before['name']}」匹配度 {before:.1f}% → {after:.1f}%。"
    )
    goal_state = st.session_state.get("goal_agent")
    uid = st.session_state.get("cc_user_id")
    if goal_state is None and uid and is_database_configured():
        try:
            goal_state = load_goal_record(str(uid))
        except Exception:
            goal_state = None
    if goal_state and goal_state.get("status") == "active":
        auto = auto_review_after_checkin(goal_state, newp, new_progress)
        st.session_state["goal_agent"] = auto["goal"]
        if uid and is_database_configured():
            try:
                save_goal_record(str(uid), auto["goal"])
            except Exception:
                pass
        if auto.get("message"):
            flash += "\n\n" + auto["message"]
            st.session_state["_goal_flash_text"] = auto["message"]
            st.session_state["goal_flash"] = True
    st.session_state["checkin_flash"] = flash
    st.rerun()

st.markdown("---")
st.markdown("### 📈 方向学习进度")
direction_courses = [c for v in roadmap_by_stage(sid).values() for c in v]
done = [c for c in direction_courses if c["id"] in set(profile.get("learned_courses", []))]
pct = len(done) / len(direction_courses) if direction_courses else 0
st.markdown(f"**{direction['icon']} {direction['name']}** — 已学 **{len(done)} / {len(direction_courses)}** 门 · {int(pct * 100)}%")
st.progress(pct)

stage_cols = st.columns(4)
for stage_no, col in zip((1, 2, 3, 4), stage_cols):
    cs = roadmap_by_stage(sid).get(stage_no, [])
    ndone = sum(1 for c in cs if c["id"] in set(profile.get("learned_courses", [])))
    state = "🏅 已完成" if cs and ndone == len(cs) else f"{ndone}/{len(cs)} 门"
    with col:
        st.markdown(
            f'<div class="cc-card"><div style="font-size:1.05rem">{STAGE_META[stage_no]["icon"]} {STAGE_META[stage_no]["name"]}</div>'
            f'<div class="cc-muted">{state}</div></div>', unsafe_allow_html=True)

st.markdown("---")
st.markdown("### 📋 打卡记录")
checkins = list(reversed(progress.get("checkins", [])))
if checkins:
    with st.container(height=360, border=False):
        for _x in checkins[:50]:
            _cname = all_courses_by_id.get(_x.get("course_id"), {}).get("name", _x.get("course_id", ""))
            _note = html.escape(str(_x.get("note", "") or ""))
            st.markdown(
                f'<div class="cc-checkin-row"><div class="cc-checkin-date">{html.escape(str(_x.get("date", "")))}'
                f'<span class="cc-muted"> {html.escape(str(_x.get("time", "")))}</span></div>'
                f'<div class="cc-checkin-main"><b>{html.escape(str(_cname))}</b>'
                f'{"<div class=cc-checkin-note>" + _note + "</div>" if _note else ""}</div>'
                f'<div class="cc-checkin-min">+{int(_x.get("minutes", 0) or 0)} 分钟</div></div>',
                unsafe_allow_html=True,
            )
else:
    st.info("还没有打卡记录。在上方选择课程、填好学习分钟数并点击「记录学习打卡」吧。")

st.page_link("pages/3_学习路线.py", label="🗺️ 查看路线与剩余周计划 →")
