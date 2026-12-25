# -*- coding: utf-8 -*-
"""AI 学习问答反馈 → 下一次回答的改进提示（轻量反馈学习）。"""
from __future__ import annotations

from collections import Counter


def summarize_feedback(rows: list[dict]) -> dict:
    up = sum(1 for r in rows if int(r.get("rating", 0)) > 0)
    down = sum(1 for r in rows if int(r.get("rating", 0)) < 0)
    return {"total": len(rows), "up": up, "down": down,
            "good_rate": round(up / len(rows), 2) if rows else None}


def build_feedback_guidance(rows: list[dict], limit: int = 3) -> str:
    """把最近被点踩的原因汇总成一句提示，传给下一轮回答的 prompt（反馈学习闭环）。"""
    reasons = [str(r.get("reason", "")).strip() for r in rows if int(r.get("rating", 0)) < 0]
    reasons = [x for x in reasons if x]
    if not reasons:
        return ""
    top = Counter(reasons).most_common(limit)
    joined = "；".join(f"{r}（{n} 次）" if n > 1 else r for r, n in top)
    return f"此前用户对同类回答的负反馈：{joined}。请更具体、先给步骤再解释，避免再犯。"
