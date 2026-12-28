# -*- coding: utf-8 -*-
"""学习计划：按每周可投入时间，把学习路线排成周计划。"""
from __future__ import annotations

import html

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.data import direction_by_id
from compass.engine import STAGE_META, build_learning_plan, match_level, recommend_directions
from compass.state import get_profile, get_selected_direction, set_selected_direction
from datetime import date, timedelta
from compass.database import clear_goal_record, is_database_configured, load_goal_record, save_goal_record
from compass.agent_loop import build_goal_nudges, evaluate_goal_health, list_agent_runs, run_goal_agent, save_agent_run
from compass.goal_agent import build_goal_plan, replan_goal, review_goal, start_goal
from compass.progress import load_progress
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("学习规划", "🗓️")
sidebar_profile()


def _go_to_goal_from_quick(direction_name: str, target_weeks: int, sim_weekly: int) -> None:
    """快速试算 → 正式目标：用 on_click 回调改 radio（不能在本轮 widget 实例化后直接改 key）。"""
    st.session_state["study_plan_view"] = "🎯 正式目标 · 学习 Agent"
    if not st.session_state.get("goal_nl_text"):
        st.session_state["goal_nl_text"] = f"我想{target_weeks}周内学好{direction_name}，每周{sim_weekly}小时"


compact_header("CAREER COMPASS · 学习规划", "🗓️ 学习规划",
               "一个工作台两种用法：快速试算拖动每周学时即时看时间线；正式目标由学习 Agent 诊断可行性、保存周计划并自动复盘重排。",
               ["⚡ 快速试算排期", "🎯 Agent 可行性诊断", "🔄 落后自动重排"])

view = st.segmented_control(
    "选择视图",
    options=["⚡ 快速试算", "🎯 正式目标 · 学习 Agent"],
    default="⚡ 快速试算",
    required=True,
    label_visibility="collapsed",
    key="study_plan_view",
) or "⚡ 快速试算"

if view == "⚡ 快速试算":
    profile = get_profile()
    results = recommend_directions(profile)
    ordered = [r["id"] for r in results]
    saved = get_selected_direction()
    default_id = saved if saved in ordered else ordered[0]

    st.markdown("### ⚡ 快速试算：周学习计划")
    st.caption("拖动每周学习时间，立刻看「多久学完、这周学什么」。试算不保存为正式目标。")

    opts = {r["id"]: f"{r['icon']} {r['name']} · 匹配 {r['total_score']:.0f}%" for r in results}
    sid = st.selectbox("选择方向", ordered, index=ordered.index(default_id), format_func=lambda x: opts[x], key="plan_direction")
    if sid != saved:
        set_selected_direction(sid)
    direction = direction_by_id(sid)

    sl, sr = st.columns([2, 1])
    with sl:
        sim_weekly = st.slider("如果每周学习（小时）", 1, 40, int(profile.get("weekly_hours", 10)), key="plan_sim_weekly")
    with sr:
        st.caption("💡 拖动滑块，下面的时间线会即时更新。")
    tp = dict(profile, weekly_hours=sim_weekly)
    plan = build_learning_plan(tp, sid)

    c = st.columns(3)
    c[0].metric("待学课程", f"{plan['pending_count']} 门")
    c[1].metric("待学学时", f"{plan['total_hours']} h")
    c[2].metric("预计完成", f"{plan['estimated_weeks']} 周")

    target = int(profile.get("target_weeks", 12))
    if plan["estimated_weeks"] <= target:
        st.success(f"🎯 按每周 {sim_weekly} 小时的节奏，预计 {plan['estimated_weeks']} 周完成，在你的 {target} 周目标之内。")
    else:
        need = max(1, round(plan["total_hours"] / max(target, 1)))
        st.warning(f"⏳ 按每周 {sim_weekly} 小时预计需要 {plan['estimated_weeks']} 周，超过你的 {target} 周目标。把每周时间提高到约 {need} 小时，或减少待学课程，就能按期完成。")

    if not plan["rows"]:
        st.success("🎉 这个方向的课程都已经被你标记为已学了，没有需要排期的课程。")
    else:
        st.markdown("### 🚀 第一周从这里开始")
        first = plan["rows"][0]
        st.info(f"**第 {first['week_start']} 周**：先学《{first['course']}》· {first['hours']} 学时 · {first['stage_name']}")

        plan_df = pd.DataFrame(plan["rows"])
        show = plan_df[["week_range", "course", "stage_name", "hours", "weeks"]].copy()
        show.columns = ["周次", "课程", "阶段", "学时", "预计周数"]

        st.markdown("### 📈 学习时间线")
        fig = px.bar(plan_df, x="weeks", y="course", base="week_start", orientation="h",
                     color="stage_name", labels={"weeks": "周数", "course": "课程", "stage_name": "阶段"},
                     color_discrete_sequence=["#818cf8", "#38bdf8", "#34d399", "#fbbf24"])
        fig.update_layout(height=max(360, 26 * len(plan_df) + 90), margin=dict(l=0, r=20, t=10, b=0), legend_title_text="阶段")
        st.plotly_chart(fig, width="stretch")
        st.caption("横轴 = 从第 1 周开始的累计周数。每一条代表一门课的预计排期。")

        with st.expander(f"📅 周计划明细表（{len(show)} 条）", expanded=False):
            st.dataframe(show, width="stretch", hide_index=True, height=min(520, 40 + 35 * len(show)))
            st.download_button("⬇️ 下载我的周学习计划 CSV", data=show.to_csv(index=False).encode("utf-8-sig"),
                               file_name=f"career_compass_study_plan_{sid}.csv", mime="text/csv")

    st.markdown("---")
    st.markdown("### 🧭 里程碑")
    for i in (1, 2, 3, 4):
        stage_rows = [r for r in plan["rows"] if r["stage"] == i]
        if stage_rows:
            st.markdown(f"- {STAGE_META[i]['icon']} **{STAGE_META[i]['name']}**：第 {stage_rows[0]['week_start']}–{stage_rows[-1]['week_end']} 周 · {len(stage_rows)} 门课")

    st.button("🎯 把这份试算升级为正式目标 →", key="quick_to_goal_btn", type="primary",
              on_click=_go_to_goal_from_quick, args=(direction["name"], target, sim_weekly))
    st.page_link("pages/7_报告导出.py", label="📄 把这份计划导出成报告 →")
else:
    st.markdown("### 🎯 目标学习 Agent")
    st.caption("说清楚想多久达到什么目标，Agent 读取画像 → 拆技能缺口 → 生成周计划 → 按学习打卡复盘 → 落后自动重排。")
    profile = get_profile()
    recs = recommend_directions(profile)
    user_id = st.session_state.get("cc_user_id")
    can_persist = bool(user_id and is_database_configured())

    if "goal_agent" not in st.session_state:
        st.session_state["goal_agent"] = None
        if can_persist:
            try:
                st.session_state["goal_agent"] = load_goal_record(str(user_id))
            except Exception:
                st.session_state["goal_agent"] = None


    if st.session_state.pop("goal_flash", None):
        st.success(st.session_state.pop("_goal_flash_text", ""))

    st.markdown("### 🧭 Agent 工作流")
    st.caption("① 读取画像 → ② 分析方向与技能缺口 → ③ 生成周计划 → ④ 按打卡复盘 → ⑤ 落后自动重排")


    def _save_goal(goal: dict | None) -> None:
        try:
            if can_persist and goal is not None:
                save_goal_record(str(user_id), goal)
        except Exception:
            pass


    def _clear_goal() -> None:
        st.session_state["goal_agent"] = None
        if can_persist:
            try:
                clear_goal_record(str(user_id))
            except Exception:
                pass


    goal = st.session_state.get("goal_agent")

    if not goal:
        st.markdown("### 🎯 说一句话，让 Agent 理解你的目标")
        st.caption("例如：8 周后能投后端实习，每周 15 小时。Agent 会自动识别方向、期限和每周投入；识别不到的字段会用画像默认值并在下方说明。")

        with st.form("goal_agent_nl_form"):
            nl_goal = st.text_input("你的目标", placeholder="例如：8 周后能投后端实习，每周 15 小时", key="goal_nl_text")
            nl_submit = st.form_submit_button("🚀 让 Agent 理解目标并制定计划", type="primary", width="stretch")

        if nl_submit:
            if not nl_goal.strip():
                st.warning("先写一句你的目标，例如：8 周后能投后端实习。")
            else:
                _memory_runs = list_agent_runs(st.session_state.get("cc_user_id") if can_persist else None, 10)
                run = run_goal_agent(nl_goal, profile, memory_runs=_memory_runs)
                st.session_state["goal_last_run"] = run
                st.session_state["goal_draft"] = run["draft"]
                save_agent_run(run, st.session_state.get("cc_user_id"))
                st.rerun()

        last_run = st.session_state.get("goal_last_run")
        if last_run and last_run.get("draft"):
            pa = last_run.get("parsed", {})
            st.success(f"🤖 我理解的目标：{pa.get('interpretation', '')}（置信度：{pa.get('confidence', '')}　解析：{last_run.get('parse_source', 'rule')}）")
            for a in pa.get("assumptions", []):
                st.caption("⚠️ " + a)
            if pa.get("constraints"):
                st.caption("🧵 我记下的约束：" + "；".join(pa["constraints"]))
            if last_run.get("clarification_questions"):
                st.warning("🤔 Agent 还想确认：" + "　".join(last_run["clarification_questions"]))
            if (last_run.get("memory_used") or {}).get("count"):
                st.caption(f"🧠 已参考你过去的 {last_run['memory_used']['count']} 次目标记录（历史通过率 {last_run['memory_used'].get('pass_rate', 0):.0%}）")
            with st.expander(f"🪜 Agent 执行轨迹（{len(last_run.get('steps', []))} 步 · {last_run.get('decision_source', 'rule')} · 可审计）", expanded=True):
                for stp in last_run.get("steps", []):
                    st.markdown(f"**{stp['step']}. {stp.get('thought', '')}**")
                    st.code(f"{stp.get('tool', '')} {stp.get('arguments', {})}\n→ {stp.get('observation', {})}", language="json")

        with st.expander("✍️ 手动设定方向 / 周期 / 每周投入（可选）", expanded=False):
            with st.form("goal_agent_form"):
                direction_id = st.selectbox(
                    "目标方向",
                    options=[r["id"] for r in recs],
                    format_func=lambda x: f"{next(r['icon'] for r in recs if r['id']==x)} {next(r['name'] for r in recs if r['id']==x)} · 匹配 {next(r['total_score'] for r in recs if r['id']==x):.0f}%",
                    key="goal_direction",
                )
                c1, c2 = st.columns(2)
                with c1:
                    target_weeks = st.number_input("希望在多少周内完成", min_value=4, max_value=52,
                                                    value=int(profile.get("target_weeks", 12)), step=1)
                with c2:
                    weekly_hours = st.number_input("每周可投入（小时）", min_value=1, max_value=40,
                                                    value=int(profile.get("weekly_hours", 10)), step=1)
                goal_text = st.text_input("一句话目标（可选）", placeholder="例如：8 周后能投后端实习")
                submitted = st.form_submit_button("让 Agent 帮我定计划", type="primary", width="stretch")

            if submitted:
                st.session_state["goal_last_run"] = None
                st.session_state["goal_draft"] = build_goal_plan(profile, direction_id, int(target_weeks), int(weekly_hours), goal_text)
                st.rerun()

        draft = st.session_state.get("goal_draft")
        if draft:
            st.markdown("---")
            st.markdown("### 🤖 Agent 的可行性诊断")
            st.markdown(f"**🎯 目标**：{draft['goal_text']}　·　**方向**：{draft['icon']} {draft['direction_name']}（当前匹配 {draft['match_score']:.1f}%）")
            d1, d2, d3, d4 = st.columns(4)
            d1.metric("目标周期", f"{draft['target_weeks']} 周")
            d2.metric("每周投入", f"{draft['weekly_hours']} 小时")
            d3.metric("待学学时", f"{draft['total_hours']} h")
            d4.metric("预计完成", f"{draft['estimated_weeks']} 周")
            (st.success if draft["feasible"] else st.warning)(draft["verdict"])
            if not st.session_state.get("goal_last_run"):
                st.caption("📎 本次计划由学习计划引擎（规则）生成；用上方「一句话目标」可查看可审计的 Agent 工具轨迹。")

            if not draft["feasible"]:
                b1, b2 = st.columns(2)
                with b1:
                    if draft.get("required_weekly") and st.button(f"⚡ 按建议每周 {draft['required_weekly']} 小时重新排期", key="goal_adopt_weekly"):
                        st.session_state["goal_draft"] = build_goal_plan(profile, draft["direction_id"], draft["target_weeks"], draft["required_weekly"], draft["goal_text"])
                        st.rerun()
                with b2:
                    if st.button(f"🗓️ 把目标周期改为 {draft['estimated_weeks']} 周", key="goal_adopt_weeks"):
                        st.session_state["goal_draft"] = build_goal_plan(profile, draft["direction_id"], draft["estimated_weeks"], draft["weekly_hours"], draft["goal_text"])
                        st.rerun()

            if draft["missing_skills"]:
                st.markdown("**🧩 Agent 找到的核心技能缺口**：" + "、".join(draft["missing_skills"]))

            st.markdown("**📅 Agent 拆出的阶段目标**")
            if draft.get("stages"):
                st.dataframe(pd.DataFrame(draft["stages"]).rename(columns={"stage": "阶段", "name": "阶段名", "start": "起始周", "end": "结束周", "count": "课程数", "hours": "学时"})[["阶段", "阶段名", "起始周", "结束周", "课程数", "学时"]], width="stretch", hide_index=True)
            else:
                st.info("该方向所有课程均已标记为已学，无需再拆阶段课程。")

            st.markdown("**🗓️ 周计划预览**")
            if draft.get("plan_rows"):
                show = pd.DataFrame(draft["plan_rows"]).rename(columns={"week_range": "周次", "course": "课程", "stage_name": "阶段", "hours": "学时"})[["周次", "课程", "阶段", "学时"]]
                st.dataframe(show, width="stretch", hide_index=True, height=min(360, 42 + 35 * len(show)))
            else:
                st.info("暂无待排期课程，可以直接进入项目实战或求职冲刺。")

            x1, x2 = st.columns([1.4, 1])
            with x1:
                if st.button("✅ 确认，开始执行这个目标", type="primary", width="stretch", key="goal_start_btn"):
                    new_goal = start_goal(draft)
                    if st.session_state.get("goal_last_run"):
                        new_goal["last_run_id"] = st.session_state["goal_last_run"].get("run_id", "")
                    st.session_state["goal_agent"] = new_goal
                    st.session_state["cc_flow_plan_confirmed"] = True
                    _save_goal(st.session_state["goal_agent"])
                    st.session_state.pop("goal_draft", None)
                    st.rerun()
            with x2:
                if st.button("✏️ 重新设定目标", width="stretch", key="goal_reset_draft"):
                    st.session_state.pop("goal_draft", None)
                    st.rerun()
    else:
        st.markdown("---")
        progress_now = load_progress()
        rev = review_goal(goal, profile, progress_now)
        health = evaluate_goal_health(goal, profile, progress_now)
        start_d = date.fromisoformat(goal["start_date"])
        deadline = start_d + timedelta(weeks=int(goal.get("target_weeks", 12)))

        # 顶部目标状态卡：先告诉用户「现在在哪、还剩多少」，细节放到下面的 tab
        st.markdown(
            f'<div class="cc-goal-hero"><div class="cc-goal-kicker">🎯 进行中的目标 · 第 {goal.get("version", 1)} 版</div>'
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

        b1, b2, b3 = st.columns([1.2, 1, 1])
        with b1:
            if st.button("🔄 让 Agent 重新规划", type="primary", width="stretch", key="goal_replan_btn"):
                new_goal, message = replan_goal(goal, profile)
                st.session_state["goal_agent"] = new_goal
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
                st.session_state.pop("goal_draft", None)
                st.rerun()

        runs = list_agent_runs(user_id if can_persist else None, 20)
        _tab_diag, _tab_plan, _tab_review, _tab_trace = st.tabs(["📊 诊断", "🗓 周计划", "📈 复盘", "🪜 运行轨迹"])
        status_icon = {"落后": "🔴", "正常": "🟢", "领先": "🚀", "已到期限": "⏰", "刚启动": "🌱"}.get(rev["status"], "•")
        with _tab_diag:
            g1, g2, g3, g4 = st.columns(4)
            g1.metric("进度", f"{rev['progress_pct']:.0f}%")
            g2.metric("已投入", f"{rev['actual_hours']} 小时")
            g3.metric("已过时间", f"{rev['time_pct']:.0f}%")
            g4.metric("距截止", f"{max(0, (deadline - date.today()).days)} 天")
            st.progress(min(1.0, rev["progress_pct"] / 100))
            st.caption(f"开始 {goal['start_date']} · 目标截止 {deadline.isoformat()} · 当前第 {rev['current_week']} / {goal['target_weeks']} 周 · 周投入 {goal['weekly_hours']} 小时 · 第 {goal.get('version', 1)} 版计划")
            st.markdown(f"**{status_icon} Agent 复盘：{rev['status']}**")
            st.info(rev["advice"])
            e1, e2, e3 = st.columns(3)
            e1.metric("完成率", f"{health['completion_rate']:.0%}")
            e2.metric("时间进度", f"{health['time_elapsed_rate']:.0%}")
            e3.metric("风险", health["risk"])
            st.caption(("✅ 在轨" if health["on_track"] else "⚠️ 偏离") + "。" + health["criteria"])

        with _tab_plan:
            st.markdown("**🗓️ 周计划预览**")
            _active_rows = goal.get("plan_snapshot") or goal.get("plan_rows") or []
            if _active_rows:
                _plan_df = pd.DataFrame(_active_rows).rename(columns={"week_range": "周次", "course": "课程", "stage_name": "阶段", "hours": "学时"})[["周次", "课程", "阶段", "学时"]]
                st.dataframe(_plan_df, width="stretch", hide_index=True, height=min(360, 42 + 35 * len(_plan_df)))
            else:
                st.info("暂无待学课程。")
            if rev.get("current_courses"):
                st.markdown("**📌 本周任务**：" + "；".join(f"《{c}》" for c in rev["current_courses"]))
            if rev.get("next_courses"):
                st.markdown("**➡️ 下一门建议**：《" + rev["next_courses"][0] + "》")

        with _tab_review:
            if goal.get("last_auto_message"):
                st.success("最近一次自动复盘：" + str(goal.get("last_auto_message")))
            else:
                st.caption("还没有自动复盘记录。打卡后 Agent 会自动复盘；落后时会自动重排。")
            st.markdown(f"**计划重排**：第 {goal.get('version', 1)} 版 · 已重排 {goal.get('replan_count', 0)} 次")
            st.markdown("**📌 本周任务**：" + ("；".join(f"《{c}》" for c in rev.get("current_courses", [])) or "暂无"))

        with _tab_trace:
            if runs:
                for rr in runs[:8]:
                    st.markdown(f"- `{rr.get('run_id', '')}` · {rr.get('goal_text', '')} · {len(rr.get('steps', []))} 步 · {rr.get('decision_source', '')} · {rr.get('status', '')}")
            else:
                st.caption("还没有 Agent 运行记录。用上方「一句话目标」运行一次后会出现。")

        st.page_link("pages/11_学习打卡.py", label="✅ 完成学习后去「学习打卡」记录 →")
        if rev["status"] == "已到期限":
            st.page_link("pages/7_报告导出.py", label="📄 目标已到期限：去「报告导出」带走这份规划 →")

    st.markdown("---")
    st.caption("目标学习 Agent 只是学习规划助手：推荐与计划基于内置知识库的启发式规则，不构成就业承诺；请按自己的节奏调整。")
