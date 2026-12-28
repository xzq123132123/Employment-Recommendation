# -*- coding: utf-8 -*-
"""路线与计划：合并四阶段课程路线、周排期时间线与正式学习目标看板。"""
from __future__ import annotations

import html
import math
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.agent_loop import build_goal_nudges, evaluate_goal_health, list_agent_runs
from compass.data import course_by_id, direction_by_id
from compass.database import clear_goal_record, is_database_configured, load_goal_record, save_goal_record
from compass.engine import (
    STAGE_META,
    build_learning_plan,
    match_level,
    next_courses,
    recommend_directions,
    roadmap_by_stage,
)
from compass.goal_agent import build_goal_plan, replan_goal, review_goal, start_goal
from compass.progress import load_progress, record_completion
from compass.state import get_profile, get_selected_direction, save_profile, set_selected_direction
from compass.ui import compact_header, page_setup, sidebar_profile

st.session_state["cc_flow_route_viewed"] = True
page_setup("路线与计划", "🗺️")
sidebar_profile()

profile = get_profile()
results = recommend_directions(profile)
ordered_ids = [r["id"] for r in results]
saved = get_selected_direction()
default_id = saved if saved in ordered_ids else ordered_ids[0]
user_id = st.session_state.get("cc_user_id")
can_persist = bool(user_id and is_database_configured())

if "goal_agent" not in st.session_state:
    st.session_state["goal_agent"] = None
    if can_persist:
        try:
            st.session_state["goal_agent"] = load_goal_record(str(user_id))
        except Exception:
            st.session_state["goal_agent"] = None


def _save_goal(g: dict | None) -> None:
    st.session_state["goal_agent"] = g
    if can_persist and g is not None:
        try:
            save_goal_record(str(user_id), g)
        except Exception:
            pass


def _clear_goal() -> None:
    st.session_state["goal_agent"] = None
    if can_persist:
        try:
            clear_goal_record(str(user_id))
        except Exception:
            pass


compact_header(
    "CAREER COMPASS · 路线与计划",
    "路线与计划",
    "同一个方向无缝切换两种视角：四阶段课程地图（学什么、先修关系）与周排期时间线 / 正式目标复盘看板。",
    ["🧭 四阶段课程地图", "🗓️ 周排期甘特时间线", "🎯 正式目标复盘与重排"],
)

if st.session_state.pop("_profile_route_flash", False):
    _tnames = [direction_by_id(x)["name"] for x in (profile.get("target_directions") or []) if direction_by_id(x)]
    st.success(f"✅ 画像已保存！已直接围绕你的期望岗位「{' / '.join(_tnames)}」生成学习路线与周计划。")
if st.session_state.pop("_profile_empty_warn", False):
    st.warning("你还没有选择已学课程或自评技能；回到「个人画像」补充后，技能缺口与排期估算会更准确。")
if st.session_state.pop("goal_flash", None):
    st.success(st.session_state.pop("_goal_flash_text", ""))

option_labels = {r["id"]: f"{r['icon']} {r['name']} · 匹配 {r['total_score']:.0f}%" for r in results}
target_ids = [tid for tid in (profile.get("target_directions") or []) if tid in option_labels]

if target_ids:
    default_target = saved if saved in target_ids else target_ids[0]
    if len(target_ids) == 1:
        _td = direction_by_id(target_ids[0])
        st.info(f"🎯 **已锁定你的期望岗位**：{_td['icon']} **{_td['name']}**（如需更换或清空期望岗位，可去「个人画像」修改）")
        sel = target_ids[0]
    else:
        if st.session_state.get("route_target_pick") not in target_ids:
            st.session_state["route_target_pick"] = default_target
        sel = st.segmented_control(
            "🎯 切换我的期望岗位",
            options=target_ids,
            format_func=lambda x: f"{direction_by_id(x)['icon']} {direction_by_id(x)['name']}",
            required=True,
            key="route_target_pick",
        ) or default_target
    with st.expander("🔍 临时查看其他方向的路线（不改期望岗位）", expanded=False):
        _alt = st.selectbox(
            "选择其他方向预览",
            options=["（使用上方期望岗位）"] + ordered_ids,
            format_func=lambda x: x if x == "（使用上方期望岗位）" else option_labels[x],
            key="route_alt_direction_select",
        )
        if _alt != "（使用上方期望岗位）":
            sel = _alt
else:
    sel = st.selectbox(
        "选择就业方向",
        options=ordered_ids,
        index=ordered_ids.index(default_id),
        format_func=lambda x: option_labels[x],
        key="route_direction_select",
    )
if sel != saved:
    set_selected_direction(sel)
    if saved is not None:
        st.session_state["cc_flow_direction_chosen"] = True
sid = sel
direction = direction_by_id(sid)
result = next(r for r in results if r["id"] == sid)

view = st.segmented_control(
    "选择视图",
    options=["🗺️ 四阶段课程路线", "🗓️ 周排期与目标管理"],
    default="🗺️ 四阶段课程路线",
    required=True,
    label_visibility="collapsed",
    key="route_plan_view",
) or "🗺️ 四阶段课程路线"

if view == "🗺️ 四阶段课程路线":
    with st.container(border=True):
        h1, h2 = st.columns([4, 1])
        with h1:
            st.markdown(f"## {direction['icon']} {direction['name']}")
            st.markdown(f"*{direction['tagline']}*")
            st.write(direction["description"])
            st.markdown(f"**类别**：{direction['category']}　**最低学历**：{direction['min_education']}")
            st.markdown(f"**典型岗位**：{' / '.join(direction['entry_roles'])}")
        with h2:
            st.markdown(
                f'<div style="text-align:center"><div class="cc-score-label">你的匹配度</div>'
                f'<div class="cc-score-big">{result["total_score"]:.0f}%</div>'
                f'<div class="cc-pill">{match_level(result["total_score"])}</div></div>',
                unsafe_allow_html=True,
            )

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
    m[4].metric("预计完成", f"{math.ceil(pending_hours / max(weekly, 1))} 周")
    st.progress((len(done) / len(all_courses)) if all_courses else 0)
    st.caption(f"按每周 {weekly} 小时估算；已学 {len(done)}/{len(all_courses)} 门。")

    st.markdown("### 🚀 下一步优先学什么")
    st.caption("排序依据：先修已满足 → 覆盖缺口技能更多 → 阶段更早 → 学时更短。")
    nxt = next_courses(profile, sid, 4)
    if not nxt:
        st.success("🎉 这个方向的课程你都已经学过了！去试试项目实战或换个更高阶的方向吧。")
    else:
        for c in nxt:
            c1, c2 = st.columns([5, 1])
            with c1:
                st.markdown(
                    f'<div class="cc-course"><b>{html.escape(c["name"])}</b>　<span class="cc-pill">{STAGE_META.get(c["stage"], {}).get("name", "")}</span>'
                    f'<div class="cc-course-meta">⏱ {c.get("hours", 0)} 学时 · {html.escape(str(c.get("level", "")))} · 技能：{html.escape("、".join(c.get("skills", [])))}</div>'
                    f'<div class="cc-course-meta">{html.escape(str(c.get("summary", "")))}　{"📖 有完整学习包" if c.get("content_status") == "full" else "📄 仅简介"}</div></div>',
                    unsafe_allow_html=True,
                )
            with c2:
                if st.button("✅ 标记已学", key=f"next_mark_{c['id']}", width="stretch"):
                    p = get_profile()
                    p["learned_courses"] = sorted(set(p.get("learned_courses", [])) | {c["id"]})
                    save_profile(p)
                    record_completion(c["id"])
                    st.success(f"已标记《{c['name']}》为已学")
                    st.rerun()

    st.markdown("### 🗺️ 四阶段课程地图")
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
                    f'<div class="cc-course"><b>{html.escape(c["name"])}</b>　{badge}'
                    f'<div class="cc-course-meta">⏱ {c.get("hours", 0)} 学时 · {html.escape(str(c.get("level", "")))} · 先修：{html.escape(prereq_names)}</div>'
                    f'<div class="cc-course-meta">{html.escape(str(c.get("summary", "")))} · 覆盖技能：{html.escape("、".join(c.get("skills", [])))}</div></div>',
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
        st.download_button(
            "⬇️ 下载这份学习路线 CSV",
            data=df_plan.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"career_compass_route_{sid}.csv",
            mime="text/csv",
        )
else:
    goal = st.session_state.get("goal_agent")
    progress_now = load_progress()

    # ── 区域 1：进行中的正式目标看板（如有） ─────────────────────────────
    if goal and goal.get("status") == "active":
        rev = review_goal(goal, profile, progress_now)
        health = evaluate_goal_health(goal, profile, progress_now)
        start_d = date.fromisoformat(str(goal["start_date"])[:10])
        deadline = start_d + timedelta(weeks=int(goal.get("target_weeks", 12)))

        st.markdown(
            f'<div class="cc-goal-hero"><div class="cc-goal-kicker">🎯 进行中的正式目标 · 第 {goal.get("version", 1)} 版</div>'
            f'<div class="cc-goal-title">{html.escape(str(goal.get("goal_text", "")))}</div>'
            f'<div class="cc-goal-meta">{goal.get("icon", "🎯")} {html.escape(str(goal.get("direction_name", "")))}'
            f' · {goal.get("target_weeks", "")} 周 · 每周 {goal.get("weekly_hours", "")} 小时'
            f' · 截止 {deadline.isoformat()}</div></div>',
            unsafe_allow_html=True,
        )

        for _nudge in build_goal_nudges(goal, profile, progress_now):
            if _nudge.get("level") == "error":
                st.error(_nudge["message"])
            elif _nudge.get("level") == "warning":
                st.warning(_nudge["message"])
            else:
                st.info(_nudge["message"])

        b1, b2, b3 = st.columns([1.3, 1, 1])
        with b1:
            if st.button("🔄 一键重新规划剩余周次", type="primary", width="stretch", key="goal_replan_btn"):
                new_goal, message = replan_goal(goal, profile)
                _save_goal(new_goal)
                st.session_state["_goal_flash_text"] = message
                st.session_state["goal_flash"] = True
                st.rerun()
        with b2:
            if st.button("✅ 完成目标", width="stretch", key="goal_complete_btn"):
                st.session_state["_goal_flash_text"] = "🎉 目标已标记为完成！可以去「报告导出」把成果带走。"
                st.session_state["goal_flash"] = True
                _clear_goal()
                st.rerun()
        with b3:
            if st.button("❌ 放弃目标", width="stretch", key="goal_abandon_btn"):
                _clear_goal()
                st.rerun()

        runs = list_agent_runs(user_id if can_persist else None, 20)
        _tab_diag, _tab_plan, _tab_review, _tab_trace = st.tabs(["📊 诊断", "🗓️ 当前周计划", "📈 复盘", "⚡ 运行记录"])
        status_icon = {"落后": "🔴", "正常": "🟢", "领先": "🚀", "已到期限": "⏰", "刚启动": "🌱"}.get(rev["status"], "•")
        with _tab_diag:
            g1, g2, g3, g4 = st.columns(4)
            g1.metric("完成进度", f"{rev['progress_pct']:.0f}%")
            g2.metric("已投入", f"{rev['actual_hours']} 小时")
            g3.metric("已过时间", f"{rev['time_pct']:.0f}%")
            g4.metric("距截止", f"{max(0, (deadline - date.today()).days)} 天")
            st.progress(min(1.0, rev["progress_pct"] / 100))
            st.markdown(f"**{status_icon} 当前状态：{rev['status']}**（风险：{health['risk']}）")
            st.info(rev["advice"])

        with _tab_plan:
            _active_rows = goal.get("plan_snapshot") or goal.get("plan_rows") or []
            if _active_rows:
                _plan_df = pd.DataFrame(_active_rows).rename(
                    columns={"week_range": "周次", "course": "课程", "stage_name": "阶段", "hours": "学时"}
                )[["周次", "课程", "阶段", "学时"]]
                st.dataframe(_plan_df, width="stretch", hide_index=True, height=min(360, 42 + 35 * len(_plan_df)))
            else:
                st.info("暂无待学课程。")
            if rev.get("current_courses"):
                st.markdown("**📌 本周任务**：" + "；".join(f"《{c}》" for c in rev["current_courses"]))

        with _tab_review:
            if goal.get("last_auto_message"):
                st.success("最近一次自动复盘：" + str(goal.get("last_auto_message")))
            else:
                st.caption("打卡或标记学完课程后会自动复盘；落后时会自动重排。")
            st.markdown(f"**计划版本**：第 {goal.get('version', 1)} 版 · 已重排 {goal.get('replan_count', 0)} 次")

        with _tab_trace:
            if runs:
                for rr in runs[:8]:
                    st.markdown(
                        f"- `{rr.get('run_id', '')}` · {rr.get('goal_text', '')} · {len(rr.get('steps', []))} 步 · "
                        f"{rr.get('decision_source', '')} · {rr.get('status', '')}"
                    )
            else:
                st.caption("还没有智能体运行记录，去「AI 智能体工作台」对话制定目标后会记录在这里。")

        st.markdown("---")

    # ── 区域 2：可视化排期试算 & 一键启动正式目标 ─────────────────────────
    st.markdown("### ⚡ 可视化周排期试算")
    st.caption("拖动滑块实时预览「多久学完、每周学哪门课」；满意后可直接启动为正式目标，或去「AI 智能体工作台」用一句话定制。")

    sl, sr = st.columns(2)
    with sl:
        sim_weekly = st.slider("每周学习时间（小时）", 1, 40, int(profile.get("weekly_hours", 10)), key="plan_sim_weekly")
    with sr:
        sim_weeks = st.slider("期望目标周期（周）", 4, 52, int(profile.get("target_weeks", 12)), key="plan_sim_weeks")

    tp = dict(profile, weekly_hours=sim_weekly)
    plan = build_learning_plan(tp, sid)

    c = st.columns(3)
    c[0].metric("待学课程", f"{plan['pending_count']} 门")
    c[1].metric("待学学时", f"{plan['total_hours']} h")
    c[2].metric("预计完成", f"{plan['estimated_weeks']} 周")

    if plan["estimated_weeks"] <= sim_weeks:
        st.success(f"🎯 按每周 {sim_weekly} 小时预计 {plan['estimated_weeks']} 周完成，在 {sim_weeks} 周目标之内。")
    else:
        need = max(1, round(plan["total_hours"] / max(sim_weeks, 1)))
        st.warning(f"⏳ 按每周 {sim_weekly} 小时需 {plan['estimated_weeks']} 周，超过 {sim_weeks} 周目标；建议提高到约 {need} 小时/周或延长周期。")

    act1, act2 = st.columns(2)
    with act1:
        if st.button(f"🎯 按此参数启动「{direction['name']}」为正式目标", type="primary", width="stretch", key="sim_start_goal_btn"):
            draft = build_goal_plan(profile, sid, sim_weeks, sim_weekly, f"{sim_weeks} 周内完成 {direction['name']} 学习目标（每周 {sim_weekly} 小时）")
            _save_goal(start_goal(draft))
            st.session_state["cc_flow_plan_confirmed"] = True
            st.session_state["_goal_flash_text"] = f"🎯 已启动正式目标：{direction['name']}（{sim_weeks} 周 · 每周 {sim_weekly} 小时）"
            st.session_state["goal_flash"] = True
            st.rerun()
    with act2:
        st.page_link("pages/10_AI学习顾问.py", label="✨ 去 AI 智能体工作台一句话定制目标 →", width="stretch")

    if not plan["rows"]:
        st.success("🎉 这个方向的课程都已经被你标记为已学了，没有需要排期的课程。")
    else:
        plan_df = pd.DataFrame(plan["rows"])
        show = plan_df[["week_range", "course", "stage_name", "hours", "weeks"]].copy()
        show.columns = ["周次", "课程", "阶段", "学时", "预计周数"]

        st.markdown("### 📈 学习时间线")
        fig = px.bar(
            plan_df,
            x="weeks",
            y="course",
            base="week_start",
            orientation="h",
            color="stage_name",
            labels={"weeks": "周数", "course": "课程", "stage_name": "阶段"},
            color_discrete_sequence=["#6366f1", "#0ea5e9", "#10b981", "#f59e0b"],
        )
        fig.update_layout(height=max(340, 26 * len(plan_df) + 80), margin=dict(l=0, r=20, t=10, b=0), legend_title_text="阶段")
        st.plotly_chart(fig, width="stretch")

        with st.expander(f"📅 周计划明细表（{len(show)} 条）", expanded=False):
            st.dataframe(show, width="stretch", hide_index=True, height=min(500, 40 + 35 * len(show)))
            st.download_button(
                "⬇️ 下载周学习计划 CSV",
                data=show.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"career_compass_study_plan_{sid}.csv",
                mime="text/csv",
            )

    st.markdown("---")
    l1, l2 = st.columns(2)
    with l1:
        st.page_link("pages/11_学习打卡.py", label="✅ 去学习打卡记录进度 →", width="stretch")
    with l2:
        st.page_link("pages/7_报告导出.py", label="📄 导出 Word / PDF 规划报告 →", width="stretch")
