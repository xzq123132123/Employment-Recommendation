# -*- coding: utf-8 -*-
"""管理员后台：账号与审计管理 + Agent 运行观测与自动化评测看板。"""
from __future__ import annotations

import json
from collections import Counter

import pandas as pd
import plotly.express as px
import streamlit as st

from compass.account import (
    delete_user_account,
    export_user_data,
    list_password_reset_requests,
    mark_password_reset_request_done,
)
from compass.agent_eval import run_agent_evaluation, run_copilot_benchmark, run_rag_ablation_benchmark
from compass.auth import reset_user_password
from compass.database import (
    list_admin_logs,
    list_users_for_admin,
    load_all_advisor_feedback_for_admin,
    load_all_agent_runs_for_admin,
    set_user_active,
)
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("管理员后台", "🛡️")

if not st.session_state.get("cc_is_admin"):
    st.error("无权限访问：请先用管理员账号登录。")
    st.stop()

sidebar_profile()

compact_header(
    "CAREER COMPASS · 管理员后台",
    "🛡️ 管理员后台",
    "管理全部注册账号状态、处理密码找回申请、查看智能体运行观测指标并运行离线自动化评测。",
    ["👥 账号管理", "📈 Agent 观测与评测", "🔑 密码找回", "📜 审计日志"],
)

if "admin_flash" in st.session_state:
    st.success(st.session_state.pop("admin_flash"))

tab_accounts, tab_eval = st.tabs(["👥 账号与审计管理", "📈 Agent 观测与评测看板"])

with tab_accounts:
    users = list_users_for_admin()
    admin_name = str(st.session_state.get("cc_username", "admin"))
    reset_reqs = list_password_reset_requests(100)
    pending_reset = sum(1 for r in reset_reqs if r.get("status") == "pending")
    total = len(users)
    active_count = sum(1 for u in users if u["is_active"])
    disabled_count = total - active_count
    checkin_count = sum(int(u.get("checkins", 0) or 0) for u in users)

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("注册账号", f"{total} 个")
    m2.metric("正常使用", f"{active_count} 个")
    m3.metric("已停用", f"{disabled_count} 个")
    m4.metric("累计打卡", f"{checkin_count} 条")
    m5.metric("待处理找回", f"{pending_reset} 条")
    if pending_reset:
        st.warning(f"📬 有 {pending_reset} 条密码找回申请待处理，请到下方「密码找回申请」查看。")

    st.markdown("### 📋 全部注册账号")

    search = st.text_input("搜索账号", placeholder="输入账号关键词…", key="admin_user_search").strip().lower()
    status_filter = st.selectbox("状态筛选", ["全部状态", "🟢 正常", "🔴 已停用"], key="admin_status_filter")
    view = [u for u in users if not search or search in str(u["username"]).lower()]
    if status_filter == "🟢 正常":
        view = [u for u in view if u["is_active"]]
    elif status_filter == "🔴 已停用":
        view = [u for u in view if not u["is_active"]]

    if not view:
        st.info("没有找到匹配的账号。")
    else:
        def _fmt(dt):
            return dt.strftime("%Y-%m-%d %H:%M") if dt else "—"

        rows = [{
            "ID": u["id"],
            "账号": u["username"],
            "状态": "🟢 正常" if u["is_active"] else "🔴 已停用",
            "注册时间": _fmt(u.get("created_at")),
            "最近登录": _fmt(u.get("last_login_at")),
            "累计打卡": int(u.get("checkins", 0) or 0),
            "已学课程": int(u.get("completed_courses", 0) or 0),
            "AI 对话": int(u.get("advisor_messages", 0) or 0),
            "学习目标": int(u.get("learning_goals", 0) or 0),
            "Agent 运行": int(u.get("agent_runs", 0) or 0),
        } for u in view]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, height=min(480, 44 + 36 * len(rows)))
        st.download_button(
            "⬇️ 导出当前账号列表 CSV",
            data=pd.DataFrame(rows).to_csv(index=False).encode("utf-8-sig"),
            file_name="career_compass_accounts.csv",
            mime="text/csv",
            key="admin_download_accounts",
        )

        st.markdown("### ⚙️ 账号管理")
        by_id = {u["id"]: u for u in view}
        selected = st.selectbox(
            "选择要操作的账号",
            options=list(by_id),
            format_func=lambda i: f"#{i} · {by_id[i]['username']} · {'正常' if by_id[i]['is_active'] else '已停用'}",
            key="admin_select_user",
        )
        target = by_id[selected]
        st.caption(f"当前选择：**{target['username']}**（ID {target['id']}）· 当前状态：{'🟢 正常' if target['is_active'] else '🔴 已停用'}")

        _detail = export_user_data(str(target["id"])) or {}
        _profile = _detail.get("profile") or {}
        _goal = _detail.get("learning_goal")
        _runs = _detail.get("agent_runs") or []
        with st.expander(f"👤 查看该用户详情（画像 / 学习目标 / Agent 运行 {len(_runs)} 条）", expanded=False):
            st.caption("仅管理员可见；如涉及用户隐私，请按你的数据制度使用。")
            st.markdown(f"**画像**：{_profile.get('education', '未填')} · 专业 {_profile.get('major_id', '未选')} · 每周 {_profile.get('weekly_hours', '—')} 小时")
            if _goal:
                st.markdown(f"**当前学习目标**：{_goal.get('goal_text', '')} · {_goal.get('direction_name', '')} · {_goal.get('target_weeks', '')} 周 / 每周 {_goal.get('weekly_hours', '')} 小时 · 第 {_goal.get('version', 1)} 版")
            else:
                st.caption("该用户未设置学习目标。")
            if _runs:
                for _r in _runs[:5]:
                    st.caption(f"· {_r.get('goal_text', '')} · {_r.get('status', '')} · {_r.get('decision_source', '')} · {len(_r.get('steps', []))} 步")
            else:
                st.caption("暂无 Agent 运行记录。")
            st.download_button(
                "⬇️ 导出该用户全部数据 JSON",
                data=json.dumps(_detail, ensure_ascii=False, indent=2).encode("utf-8"),
                file_name=f"career_compass_user_{target['username']}.json",
                mime="application/json",
                key=f"admin_download_user_{target['id']}",
            )

        c1, c2 = st.columns([1, 2])
        with c1:
            if target["is_active"]:
                if st.button("🚫 停用该账号", key="admin_toggle_active", type="primary", width="stretch"):
                    ok, msg = set_user_active(target["id"], False, admin_name)
                    if ok:
                        st.session_state["admin_flash"] = msg
                        st.rerun()
                    st.error(msg)
            else:
                if st.button("✅ 恢复该账号", key="admin_toggle_active", type="primary", width="stretch"):
                    ok, msg = set_user_active(target["id"], True, admin_name)
                    if ok:
                        st.session_state["admin_flash"] = msg
                        st.rerun()
                    st.error(msg)
        with c2:
            st.caption("停用后：该账号无法登录，但个人画像、打卡记录和历史数据都会保留；恢复后可继续使用原账号登录。")

        st.markdown("### 🔑 重置账号密码")
        with st.form("admin_reset_pwd_form"):
            new_pwd = st.text_input("新密码（10–15 位）", type="password", key="admin_reset_pwd")
            new_pwd2 = st.text_input("确认新密码", type="password", key="admin_reset_pwd2")
            do_reset = st.form_submit_button("重置该账号的密码", width="stretch")
        if do_reset:
            if new_pwd != new_pwd2:
                st.error("两次输入的新密码不一致")
            else:
                ok, msg = reset_user_password(target["id"], new_pwd, admin_name)
                if ok:
                    st.session_state["admin_flash"] = msg + "，请把新密码告知该用户"
                    st.rerun()
                st.error(msg)

        st.markdown("### 🗑️ 删除账号（管理员）")
        st.caption("永久删除该用户的账号、画像、打卡、学习目标、Agent 运行记录和 AI 对话，无法恢复。")
        del_confirm = st.text_input("输入该账号的账号名以确认删除", key=f"admin_delete_confirm_{target['id']}")
        if st.button(
            "永久删除该账号",
            key="admin_delete_account",
            type="primary",
            disabled=(del_confirm.strip() != target["username"]),
            width="stretch",
        ):
            ok, msg = delete_user_account(str(target["id"]), actor=admin_name)
            if ok:
                st.session_state["admin_flash"] = msg
                st.rerun()
            st.error(msg)

    st.markdown("---")
    st.markdown("### 📬 密码找回申请")
    if not reset_reqs:
        st.info("暂无密码找回申请。用户在登录页提交「忘记密码」申请后会出现在这里。")
    else:
        req_rows = [{
            "ID": r["id"], "账号": r["username"], "备注": r.get("note", ""),
            "状态": "⏳ 待处理" if r.get("status") == "pending" else "✅ 已处理",
            "提交时间": str(r.get("created_at", ""))[:16],
        } for r in reset_reqs]
        st.dataframe(pd.DataFrame(req_rows), width="stretch", hide_index=True, height=min(240, 44 + 34 * len(req_rows)))
        pending = [r for r in reset_reqs if r.get("status") == "pending"]
        if pending:
            pick = st.selectbox(
                "选择要标记的申请",
                options=[r["id"] for r in pending],
                format_func=lambda i: f"#{i} · {next(r['username'] for r in pending if r['id'] == i)}",
            )
            if st.button("标记为已处理", key="admin_handle_reset_req"):
                mark_password_reset_request_done(pick, admin_name)
                st.session_state["admin_flash"] = "已把密码找回申请标记为已处理。请在「重置账号密码」里为用户设置新密码。"
                st.rerun()

    st.markdown("---")
    st.markdown("### 📜 管理员操作记录")
    logs = list_admin_logs(200)
    if not logs:
        st.info("还没有管理员操作记录。停用、恢复账号或重置密码后，这里会出现记录。")
    else:
        log_rows = [{
            "时间": lg["created_at"].strftime("%Y-%m-%d %H:%M") if lg.get("created_at") else "—",
            "管理员": lg["admin_username"],
            "操作": lg["action"],
            "账号": lg["target_username"] or f"ID {lg['target_user_id']}",
            "详情": lg.get("detail") or "",
        } for lg in logs]
        st.dataframe(pd.DataFrame(log_rows), width="stretch", hide_index=True, height=min(360, 44 + 34 * len(log_rows)))


with tab_eval:
    st.markdown("### 📡 线上智能体运行观测（Telemetry）")
    all_runs = load_all_agent_runs_for_admin(300)
    all_fb = load_all_advisor_feedback_for_admin(300)

    total_runs = len(all_runs)
    llm_runs = sum(1 for r in all_runs if str(r.get("decision_source", "")).startswith("glm") or "llm" in str(r.get("decision_source", "")))
    tool_counter: Counter[str] = Counter()
    total_steps = 0
    for r in all_runs:
        for s in (r.get("steps") or []):
            if isinstance(s, dict) and s.get("tool"):
                tool_counter[str(s["tool"])] += 1
                total_steps += 1
    up_cnt = sum(1 for f in all_fb if int(f.get("rating", 0)) > 0)
    down_cnt = sum(1 for f in all_fb if int(f.get("rating", 0)) < 0)
    sat_rate = f"{(up_cnt / (up_cnt + down_cnt) * 100):.0f}%" if (up_cnt + down_cnt) else "暂无反馈"

    t1, t2, t3, t4 = st.columns(4)
    t1.metric("累计 Agent 运行", f"{total_runs} 次")
    t2.metric("GLM 自主决策占比", f"{(llm_runs / total_runs * 100):.0f}%" if total_runs else "—")
    t3.metric("累计工具调用步数", f"{total_steps} 步")
    t4.metric("用户好评率", sat_rate, delta=f"👍 {up_cnt} / 👎 {down_cnt}" if (up_cnt + down_cnt) else None)

    if tool_counter:
        df_tools = pd.DataFrame(
            [{"工具": k, "调用次数": v} for k, v in tool_counter.most_common(12)]
        ).sort_values("调用次数")
        fig_t = px.bar(
            df_tools,
            x="调用次数",
            y="工具",
            orientation="h",
            text="调用次数",
            color="调用次数",
            color_continuous_scale=["#c7d2fe", "#6366f1", "#4338ca"],
        )
        fig_t.update_traces(textposition="outside")
        fig_t.update_layout(height=320, margin=dict(l=0, r=30, t=10, b=0), coloraxis_showscale=False, yaxis_title=None)
        st.plotly_chart(fig_t, width="stretch")
    else:
        st.info("暂无云端 Agent 工具调用记录；登录账号在 AI 工作台发起任务后，这里会自动统计工具调用频次分布。")

    neg_fb = [f for f in all_fb if int(f.get("rating", 0)) < 0]
    if neg_fb:
        with st.expander(f"👎 查看最近 {len(neg_fb)} 条负反馈原因（用于持续改进 Prompt 与工具）", expanded=False):
            st.dataframe(
                pd.DataFrame([{"时间": f["created_at"], "问题": f["question"][:60], "点踩原因": f["reason"] or "未填"} for f in neg_fb[:30]]),
                width="stretch",
                hide_index=True,
            )

    st.markdown("---")
    st.markdown("### 🧪 一键离线自动化评测集（40 项端到端基准）")
    st.caption(
        "覆盖 **16 项 ReAct 工具编排 / Self-RAG 改写扩检与诚实拒答 / HITL 审批安全 / 防编造红线** "
        "+ **24 项中文多表达目标解析**，本地秒级跑完不消耗 GLM 额度。"
    )
    if st.button("▶️ 运行全量智能体自动化评测（40 项用例 + RAG 消融）", type="primary", key="admin_run_eval_btn"):
        with st.spinner("正在执行 40 项智能体自动化评测与 RAG 消融实验…"):
            st.session_state["admin_eval_report"] = {
                "copilot": run_copilot_benchmark(),
                "goal": run_agent_evaluation(use_llm=False),
                "rag_ablation": run_rag_ablation_benchmark(),
            }

    rep = st.session_state.get("admin_eval_report")
    if rep:
        bm = rep["copilot"]
        ge = rep["goal"]
        total_all = bm["total"] + ge["total"]
        passed_all = bm["passed"] + ge["passed"]

        e1, e2, e3, e4, e5 = st.columns(5)
        e1.metric("综合通过率", f"{passed_all}/{total_all}", delta=f"{passed_all / total_all * 100:.1f}%")
        e2.metric("工具编排准确率", f"{bm['dimensions'].get('工具编排', {}).get('rate', 0) * 100:.0f}%")
        e3.metric("Self-RAG 命中/拒答", f"{bm['dimensions'].get('Self-RAG', {}).get('rate', 0) * 100:.0f}%")
        e4.metric("HITL & 安全红线", f"{((bm['dimensions'].get('HITL 审批', {}).get('passed', 0) + bm['dimensions'].get('安全红线', {}).get('passed', 0)) / max(1, bm['dimensions'].get('HITL 审批', {}).get('total', 0) + bm['dimensions'].get('安全红线', {}).get('total', 0))) * 100:.0f}%")
        e5.metric("平均 / P95 耗时", f"{bm['avg_latency_ms']} ms", delta=f"P95 {bm['p95_latency_ms']} ms")

        st.markdown("#### 📋 ReAct + Self-RAG + HITL 16 项评测明细")
        df_bm = pd.DataFrame([
            {
                "编号": r["id"],
                "维度": r["dimension"],
                "测试场景": r["name"],
                "结果": "✅ 通过" if r["passed"] else "❌ 失败",
                "耗时(ms)": r["latency_ms"],
                "观测详情": r["detail"],
            }
            for r in bm["rows"]
        ])
        st.dataframe(df_bm, width="stretch", hide_index=True, height=min(520, 44 + 34 * len(df_bm)))

        ab = rep.get("rag_ablation")
        if ab:
            st.markdown("#### 🔬 L2 Self-RAG 检索消融对比（纯 BM25 vs 向量 + BM25 RRF 混合检索）")
            ab_df = pd.DataFrame([
                {"检索策略": "纯 BM25 基线", "Recall@3": f"{ab['bm25_only']['recall_at_3']*100:.1f}%", "MRR": f"{ab['bm25_only']['mrr']:.3f}", "无关拒答准确率": f"{ab['bm25_only']['abstention_acc']*100:.0f}%"},
                {"检索策略": "向量 + BM25 RRF + Self-RAG", "Recall@3": f"{ab['hybrid_self_rag']['recall_at_3']*100:.1f}%", "MRR": f"{ab['hybrid_self_rag']['mrr']:.3f}", "无关拒答准确率": f"{ab['hybrid_self_rag']['abstention_acc']*100:.0f}%"},
            ])
            st.dataframe(ab_df, width="stretch", hide_index=True)

        with st.expander(f"🎯 目标解析 24 项基准明细（{ge['passed']}/{ge['total']} 通过）", expanded=False):
            st.json(ge["metrics"])

        st.download_button(
            "⬇️ 导出完整评测报告 JSON",
            data=json.dumps(rep, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="career_compass_agent_eval_report.json",
            mime="application/json",
            key="admin_download_eval_json",
        )
