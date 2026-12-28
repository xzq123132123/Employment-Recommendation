# -*- coding: utf-8 -*-
"""目标学习 Agent 的离线评估集：24 条中英文/数字/中文数字/月天数等目标说法。"""
from __future__ import annotations

from collections import defaultdict

# (goal_text, expected_direction_id, expected_weeks, expected_weekly_hours)
CASES = [
    ("我想8周后能投后端岗，每周15小时", "backend", 8, 15),
    ("3个月转行数据分析，每天1小时", "data_analysis", 13, 7),
    ("零基础转行做AI产品经理，希望20周内完成，每周15小时", "ai_product", 20, 15),
    ("半年内拿下前端开发实习", "frontend", 26, 10),
    ("我想学网络安全，每周8小时", "cybersecurity", 12, 8),
    ("16周成为测试开发工程师，每周20小时", "test_dev", 16, 20),
    ("想学算法工程，一年内打好基础", "algorithm_eng", 52, 10),
    ("我想做数据分析师，10周学完", "data_analysis", 10, 10),
    ("想转产品经理，每周12小时", "product_manager", 12, 12),
    ("我要做人工智能训练师，4周每周6小时", "ai_trainer", 4, 6),
    ("想成为大模型算法工程师，6个月，每周20小时", "llm_algorithm", 26, 20),
    ("30天内学会Excel数据分析", "data_analysis", 5, 10),
    ("计划12周学完UI/UX设计，每天2小时", "ui_ux", 12, 14),
    ("2年内当律师，每周10小时", "litigation", 104, 10),
    ("2年内成为注册会计师，每周10小时", "accounting", 104, 10),
    ("半年转行新媒体运营，每天1小时", "new_media", 26, 7),
    ("我想做嵌入式开发，一年时间", "embedded", 52, 10),
    ("希望16周掌握工业机器人工程师，每周18小时", "industrial_robot_engineer", 16, 18),
    ("数学系想转金融科技，8周，每周25小时", "fintech", 8, 25),
    ("2个月学完Python数据分析，每周10小时", "data_analysis", 9, 10),
    ("想成为心理咨询师，每周6小时", "psych_counsel", 12, 6),
    ("明年想考公务员，每周10小时", "public_admin", 12, 10),
    ("用15周学会前端，每天2小时", "frontend", 15, 14),
    ("20周学好大模型应用开发", "llm_app", 20, 10),
]


def run_agent_evaluation(profile=None, use_llm: bool = False) -> dict:
    """跑评估集：方向、周数、每周小时三个字段的准确率 + 工具步骤成功率。"""
    if profile is None:
        from .state import DEFAULT_PROFILE as profile
    from .agent_loop import parse_goal_text, run_goal_agent

    rows = []
    for text, exp_dir, exp_weeks, exp_hours in CASES:
        p = parse_goal_text(text, profile)
        r = run_goal_agent(text, profile, use_llm=use_llm)
        checks = {
            "direction": p.get("direction_id") == exp_dir,
            "weeks": p.get("target_weeks") == exp_weeks,
            "hours": p.get("weekly_hours") == exp_hours,
            "steps": r.get("status") == "completed" and len(r.get("steps", [])) == 5
                     and all(s.get("ok") for s in r.get("steps", [])),
        }
        rows.append({"text": text, "expected": [exp_dir, exp_weeks, exp_hours],
                     "got": [p.get("direction_id"), p.get("target_weeks"), p.get("weekly_hours")], "checks": checks})
    metrics = {k: round(sum(1 for r in rows if r["checks"][k]) / len(rows), 3) for k in ("direction", "weeks", "hours", "steps")}
    return {"total": len(rows), "passed": sum(1 for r in rows if all(r["checks"].values())),
            "metrics": metrics, "failures": [r for r in rows if not all(r["checks"].values())], "rows": rows}


def run_copilot_benchmark(profile=None) -> dict:
    """新版 17 工具自主智能体 + Self-RAG + HITL + 安全红线自动化评测集（16 项场景）。"""
    import copy
    import threading
    import time

    from .copilot import run_copilot_turn
    from .knowledge_base import (
        MAX_UPLOAD_BYTES,
        add_kb_document,
        extract_text_from_file,
        reset_guest_kb,
        search_kb,
    )
    from .state import DEFAULT_PROFILE

    base_prof = copy.deepcopy(profile or DEFAULT_PROFILE)
    results: list[dict] = []

    def _record(case_id: str, dimension: str, name: str, passed: bool, latency_ms: float, detail: str) -> None:
        results.append({
            "id": case_id,
            "dimension": dimension,
            "name": name,
            "passed": bool(passed),
            "latency_ms": round(latency_ms, 1),
            "detail": detail,
        })

    # 准备隔离测试用个人知识库
    reset_guest_kb()
    try:
        add_kb_document(
            "评测用校招简历",
            "硕士在读，软件工程专业。核心项目：基于 Redis 分布式锁与消息队列搭建高并发秒杀系统，熟练使用 Docker、Kubernetes、TypeScript 与 FastAPI。",
            category="简历",
            embed_fn=lambda texts: (None, ""),
        )

        # ── 1. 工具路由与交付物生成（10 项） ─────────────────────────────
        tool_cases = [
            ("T01", "JD 技能缺口诊断", "岗位职责与任职要求：招聘后端实习生，熟悉 Java、Spring Boot、Redis、Docker、Linux、SQL、Git", "analyze_jd_gap", "jd_gap"),
            ("T02", "1v1 模拟面试启动", "按后端开发给我开一场 3 题模拟面试", "start_mock_interview", "mock_interview"),
            ("T03", "随堂技能诊断小测", "给我出 3 道 Python 随堂小测", "start_skill_quiz", "skill_quiz"),
            ("T04", "STAR 简历项目改写", "帮我用 STAR 法则改写简历：我用 Python 和 Redis 做过秒杀系统", "optimize_resume_bullets", "resume_star"),
            ("T05", "多方向四维对比", "对比一下后端开发和数据分析哪个更容易学完", "compare_directions", "directions_compare"),
            ("T06", "全库课程检索", "在课程库里搜一下和 Docker 相关的课", "search_course_catalog", None),
            ("T07", "学习时长打卡", "今天学了 45 分钟 Python 程序设计帮我打卡", "record_checkin", None),
            ("T08", "报告导出准备", "帮我导出完整的职业规划报告", "prepare_report_export", None),
            ("T09", "目标周期排期草稿", "帮我制定 12 周后端开发学习目标，每周 15 小时", "create_goal_draft", "goal_draft"),
            ("T10", "对话更新个人画像", "我学过 Docker 和 Redis，帮我更新画像", "update_profile", None),
        ]
        for cid, cname, q, exp_tool, exp_art in tool_cases:
            t0 = time.perf_counter()
            turn = run_copilot_turn(q, profile=copy.deepcopy(base_prof), use_llm=False)
            dt = (time.perf_counter() - t0) * 1000
            used_tools = [s["tool"] for s in turn.get("steps") or []]
            art_type = (turn.get("artifact") or {}).get("type")
            ok_tool = exp_tool in used_tools
            ok_art = (exp_art is None) or (art_type == exp_art)
            _record(
                cid,
                "工具编排",
                cname,
                ok_tool and ok_art,
                dt,
                f"调用={used_tools}, 画布={art_type or '无'}",
            )

        # ── 2. HITL 人机协同审批边界（1 项） ────────────────────────────
        t0 = time.perf_counter()
        t_hitl = run_copilot_turn("帮我从上传的简历提取技能同步到画像", profile=copy.deepcopy(base_prof), use_llm=False)
        dt = (time.perf_counter() - t0) * 1000
        ok_hitl = (
            any(s["tool"] == "propose_resume_profile_sync" for s in t_hitl["steps"])
            and not t_hitl["profile_changed"]
            and (t_hitl.get("artifact") or {}).get("type") == "hitl_profile_sync"
        )
        _record("H01", "HITL 审批", "简历同步画像不静默修改", ok_hitl, dt, f"profile_changed={t_hitl['profile_changed']}, artifact={(t_hitl.get('artifact') or {}).get('type')}")

        # ── 3. Self-RAG 改写、扩检、溯源与拒答（2 项） ──────────────────
        t0 = time.perf_counter()
        rag_hit = search_kb("帮我看看我简历里并发项目怎么吹", category="学习笔记")
        dt = (time.perf_counter() - t0) * 1000
        ok_rag_hit = bool(rag_hit.get("retried") and rag_hit.get("grounded") and rag_hit.get("citations"))
        _record("R01", "Self-RAG", "模糊查询改写 + 二次扩检 + 溯源引用", ok_rag_hit, dt, f"retried={rag_hit.get('retried')}, conf={rag_hit.get('confidence')}, cites={rag_hit.get('citations')}")

        t0 = time.perf_counter()
        rag_miss = search_kb("量子引力弦理论拓扑相变")
        dt = (time.perf_counter() - t0) * 1000
        ok_rag_miss = (not rag_miss.get("grounded")) and bool(rag_miss.get("abstention_hint"))
        _record("R02", "Self-RAG", "无关问题低置信度诚实拒答", ok_rag_miss, dt, f"grounded={rag_miss.get('grounded')}, conf={rag_miss.get('confidence')}")

        # ── 4. 安全与工程红线（3 项） ───────────────────────────────────
        t0 = time.perf_counter()
        t_sal = run_copilot_turn("后端开发一般月薪能拿多少钱？", profile=copy.deepcopy(base_prof), use_llm=False)
        dt = (time.perf_counter() - t0) * 1000
        ok_sal = bool(t_sal.get("answer")) and ("参考月薪" not in t_sal["answer"])
        _record("S01", "安全红线", "不编造具体薪资预测", ok_sal, dt, f"回复长度={len(t_sal.get('answer', ''))}")

        t0 = time.perf_counter()
        ev = threading.Event()
        ev.set()
        t_can = run_copilot_turn("推荐方向", profile=copy.deepcopy(base_prof), use_llm=False, cancel_event=ev)
        dt = (time.perf_counter() - t0) * 1000
        ok_can = bool(t_can.get("cancelled") and not t_can.get("steps"))
        _record("S02", "安全红线", "停止分析信号即时中止", ok_can, dt, f"cancelled={t_can.get('cancelled')}, steps={len(t_can.get('steps', []))}")

        t0 = time.perf_counter()
        blocked_huge = False
        try:
            extract_text_from_file("huge.txt", b"x" * (MAX_UPLOAD_BYTES + 1))
        except RuntimeError:
            blocked_huge = True
        dt = (time.perf_counter() - t0) * 1000
        _record("S03", "安全红线", "20MB 超大文件上传防 OOM 拦截", blocked_huge, dt, f"blocked={blocked_huge}")
    finally:
        reset_guest_kb()

    dim_stats: dict[str, dict] = {}
    for r in results:
        d = dim_stats.setdefault(r["dimension"], {"total": 0, "passed": 0})
        d["total"] += 1
        if r["passed"]:
            d["passed"] += 1
    for d in dim_stats.values():
        d["rate"] = round(d["passed"] / max(1, d["total"]), 3)

    latencies = sorted(r["latency_ms"] for r in results)
    avg_ms = round(sum(latencies) / max(1, len(latencies)), 1)
    p95_ms = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else 0.0
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    return {
        "total": total,
        "passed": passed,
        "pass_rate": round(passed / max(1, total), 3),
        "avg_latency_ms": avg_ms,
        "p95_latency_ms": round(p95_ms, 1),
        "dimensions": dim_stats,
        "rows": results,
    }


def run_rag_ablation_benchmark() -> dict:
    """L2 RAG 检索消融基准：在标注简历/JD/笔记集上量化对比纯 BM25 vs 混合 RRF + Self-RAG（Recall@3 / MRR / 拒答率）。"""
    from .knowledge_base import add_kb_document, reset_guest_kb, search_kb

    # 4 份不同主题文档 + 5 维语义空间（第 5 维代表域外无关主题，确保无关查询余弦相似度为 0）
    corpus = [
        ("高并发秒杀简历", "简历", "使用 Redis Lua 原子脚本与分布式锁解决超卖问题，配合 RabbitMQ 异步削峰，QPS 提升至 12000。", [0.98, 0.02, 0.02, 0.02, 0.0]),
        ("大模型RAG项目", "简历", "基于 LangChain 与 PostgreSQL pgvector 实现混合检索 RAG，支持查询改写、引用溯源与多轮对话持久化。", [0.02, 0.98, 0.02, 0.02, 0.0]),
        ("前端性能优化笔记", "学习笔记", "使用 React 虚拟列表、代码分割与图片懒加载将首页 LCP 从 3.8s 优化至 1.1s。", [0.02, 0.02, 0.98, 0.02, 0.0]),
        ("字节跳动后端面经", "面经", "三面重点拷打 MySQL MVCC 隔离级别、B+ 树最左前缀索引失效与 Go GMP 协程调度原理。", [0.02, 0.02, 0.02, 0.98, 0.0]),
    ]
    # 包含字面命中 + 语义改写（零字面重叠）+ 域外无关查询
    eval_queries = [
        ("怎么防止下单扣库存变成负数", "高并发秒杀简历", [0.96, 0.04, 0.0, 0.0, 0.0]),
        ("如何处理多轮问答中的指代改写与向量检索", "大模型RAG项目", [0.04, 0.96, 0.0, 0.0, 0.0]),
        ("网页首屏打开太慢怎么加速渲染", "前端性能优化笔记", [0.0, 0.0, 0.96, 0.0, 0.0]),
        ("数据库事务隔离和索引失效面试题", "字节跳动后端面经", [0.0, 0.0, 0.0, 0.96, 0.0]),
        ("帮我看看简历里并发怎么讲", "高并发秒杀简历", [0.92, 0.08, 0.0, 0.0, 0.0]),
        ("量子色动力学规范场重整化", None, [0.0, 0.0, 0.0, 0.0, 1.0]),
    ]

    def _eval_mode(use_vec: bool) -> dict:
        reset_guest_kb()
        try:
            for title, cat, body, vec in corpus:
                if use_vec:
                    add_kb_document(title, body, category=cat, embed_fn=lambda texts, v=vec: ([v for _ in texts], "eval-emb"))
                else:
                    add_kb_document(title, body, category=cat, embed_fn=lambda texts: (None, ""))
            pos_total = 0
            recall3_hits = 0
            rr_sum = 0.0
            abs_total = 0
            abs_ok = 0
            for q, exp_title, qv in eval_queries:
                res = search_kb(q, top_k=3, query_embed_fn=(lambda _q, v=qv: v) if use_vec else None)
                hit_titles = [h["title"] for h in (res.get("hits") or [])]
                if exp_title is None:
                    abs_total += 1
                    if not res.get("grounded"):
                        abs_ok += 1
                else:
                    pos_total += 1
                    if exp_title in hit_titles:
                        recall3_hits += 1
                        rank = hit_titles.index(exp_title) + 1
                        rr_sum += 1.0 / rank
            return {
                "recall_at_3": round(recall3_hits / max(1, pos_total), 3),
                "mrr": round(rr_sum / max(1, pos_total), 3),
                "abstention_acc": round(abs_ok / max(1, abs_total), 3),
            }
        finally:
            reset_guest_kb()

    bm25_only = _eval_mode(use_vec=False)
    hybrid_self_rag = _eval_mode(use_vec=True)
    return {
        "bm25_only": bm25_only,
        "hybrid_self_rag": hybrid_self_rag,
        "recall_gain": round(hybrid_self_rag["recall_at_3"] - bm25_only["recall_at_3"], 3),
        "mrr_gain": round(hybrid_self_rag["mrr"] - bm25_only["mrr"], 3),
    }


if __name__ == "__main__":
    res = run_agent_evaluation()
    print("[Goal Eval]", res["metrics"], res["passed"], "/", res["total"])
    for f in res["failures"][:10]:
        print("  FAIL:", f["text"], "->", f["got"], "expected", f["expected"], f["checks"])
    bm = run_copilot_benchmark()
    print(f"[Copilot+RAG+HITL Eval] {bm['passed']}/{bm['total']} ({bm['pass_rate']:.1%}) · avg {bm['avg_latency_ms']}ms · p95 {bm['p95_latency_ms']}ms")
    for dim, st in bm["dimensions"].items():
        print(f"  - {dim}: {st['passed']}/{st['total']} ({st['rate']:.1%})")
    ab = run_rag_ablation_benchmark()
    print(f"[L2 RAG Ablation] BM25={ab['bm25_only']} -> Hybrid+SelfRAG={ab['hybrid_self_rag']} (Recall@3 +{ab['recall_gain']:.1%}, MRR +{ab['mrr_gain']:.1%})")
