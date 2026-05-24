"""薪资解析模块：将原始薪资字符串标准化为数值字段"""

import re
import pandas as pd


def parse_salary(salary_str: str) -> dict:
    """
    解析薪资字符串，返回结构化薪资数据。

    支持格式：
    - 20-40K / 25-35k（标准K范围）
    - 20-40K·14薪 / 30-60K·16薪（K+薪数）
    - 15K以下 / 50K以上（K单值）
    - 1.5-2.5万 / 1-2万·13薪（万单位）
    - 8千-1.2万 / 8千-1.2万·13薪（混合千/万）
    - 200-300元/天 / 200元/天（日薪）
    - 面议 / 薪资保密

    返回字段：
    - salary_min: 最低月薪（元）
    - salary_max: 最高月薪（元）
    - salary_avg: 平均月薪（元）
    - salary_months: 发薪月数
    - salary_yearly: 年薪（元）
    - salary_type: 薪资类型（月薪/日薪/面议）
    - salary_valid: 是否为有效薪资（面议/薪资保密为 False）
    """
    result = {
        "salary_min": None,
        "salary_max": None,
        "salary_avg": None,
        "salary_months": 12,
        "salary_yearly": None,
        "salary_type": "面议",
        "salary_valid": False,
    }

    if not isinstance(salary_str, str) or not salary_str.strip():
        return result

    s = salary_str.strip()

    # ── 无效薪资 ──
    if any(kw in s for kw in ["面议", "薪资保密", "保密"]):
        return result

    # ── 提取薪数（·14薪、·16薪 等） ──
    months = 12
    month_match = re.search(r"[·.\s]*(\d+)\s*薪", s)
    if month_match:
        months = int(month_match.group(1))

    # ── 日薪格式：200-300元/天 或 200元/天 ──
    daily_range = re.search(r"(\d+(?:\.\d+)?)[-\s]+(\d+(?:\.\d+)?)\s*元\s*/\s*天", s)
    if daily_range:
        d_min = float(daily_range.group(1))
        d_max = float(daily_range.group(2))
        result["salary_min"] = round(d_min * 22)
        result["salary_max"] = round(d_max * 22)
        result["salary_avg"] = round((d_min + d_max) / 2 * 22)
        result["salary_months"] = 12
        result["salary_yearly"] = round(result["salary_avg"] * 12)
        result["salary_type"] = "日薪"
        result["salary_valid"] = True
        return result

    daily_single = re.search(r"(\d+(?:\.\d+)?)\s*元\s*/\s*天", s)
    if daily_single:
        d = float(daily_single.group(1))
        result["salary_min"] = round(d * 22)
        result["salary_max"] = round(d * 22)
        result["salary_avg"] = round(d * 22)
        result["salary_months"] = 12
        result["salary_yearly"] = round(result["salary_avg"] * 12)
        result["salary_type"] = "日薪"
        result["salary_valid"] = True
        return result

    # ── 万单位格式：1.5-2.5万、1-2万·13薪 ──
    wan_range = re.search(r"(\d+(?:\.\d+)?)[-\s]+(\d+(?:\.\d+)?)\s*万", s)
    if wan_range:
        w_min = float(wan_range.group(1)) * 10000
        w_max = float(wan_range.group(2)) * 10000
        result["salary_min"] = round(w_min)
        result["salary_max"] = round(w_max)
        result["salary_avg"] = round((w_min + w_max) / 2)
        result["salary_months"] = months
        result["salary_yearly"] = round(result["salary_avg"] * months)
        result["salary_type"] = "月薪"
        result["salary_valid"] = True
        return result

    # ── 混合千/万格式：8千-1.2万 ──
    mixed_match = re.search(r"(\d+(?:\.\d+)?)\s*千\s*[-~]\s*(\d+(?:\.\d+)?)\s*万", s)
    if mixed_match:
        v_min = float(mixed_match.group(1)) * 1000
        v_max = float(mixed_match.group(2)) * 10000
        result["salary_min"] = round(v_min)
        result["salary_max"] = round(v_max)
        result["salary_avg"] = round((v_min + v_max) / 2)
        result["salary_months"] = months
        result["salary_yearly"] = round(result["salary_avg"] * months)
        result["salary_type"] = "月薪"
        result["salary_valid"] = True
        return result

    # ── K以上 / K以下（单值） ──
    above_match = re.search(r"(\d+(?:\.\d+)?)[Kk]\s*以上", s)
    if above_match:
        val = float(above_match.group(1)) * 1000
        result["salary_min"] = round(val)
        result["salary_max"] = round(val)
        result["salary_avg"] = round(val)
        result["salary_months"] = months
        result["salary_yearly"] = round(val * months)
        result["salary_type"] = "月薪"
        result["salary_valid"] = True
        return result

    below_match = re.search(r"(\d+(?:\.\d+)?)[Kk]\s*以下", s)
    if below_match:
        val = float(below_match.group(1)) * 1000
        result["salary_min"] = round(val)
        result["salary_max"] = round(val)
        result["salary_avg"] = round(val)
        result["salary_months"] = months
        result["salary_yearly"] = round(val * months)
        result["salary_type"] = "月薪"
        result["salary_valid"] = True
        return result

    # ── 标准K范围：20-40K、25-35k ──
    k_range = re.search(r"(\d+(?:\.\d+)?)[-\s]+(\d+(?:\.\d+)?)[Kk]", s)
    if k_range:
        k_min = float(k_range.group(1)) * 1000
        k_max = float(k_range.group(2)) * 1000
        result["salary_min"] = round(k_min)
        result["salary_max"] = round(k_max)
        result["salary_avg"] = round((k_min + k_max) / 2)
        result["salary_months"] = months
        result["salary_yearly"] = round(result["salary_avg"] * months)
        result["salary_type"] = "月薪"
        result["salary_valid"] = True
        return result

    # ── 单值K：30K ──
    single_k = re.search(r"(\d+(?:\.\d+)?)[Kk](?!\S)", s)
    if single_k:
        val = float(single_k.group(1)) * 1000
        result["salary_min"] = round(val)
        result["salary_max"] = round(val)
        result["salary_avg"] = round(val)
        result["salary_months"] = months
        result["salary_yearly"] = round(val * months)
        result["salary_type"] = "月薪"
        result["salary_valid"] = True
        return result

    # ── 兜底：尝试提取纯数字范围（如 8000-15000） ──
    num_range = re.search(r"(\d+)[-\s]+(\d+)(?!\S)", s)
    if num_range:
        n_min = float(num_range.group(1))
        n_max = float(num_range.group(2))
        # 如果数值较大（>1000），认为是元
        if n_min > 1000 and n_max > 1000:
            result["salary_min"] = round(n_min)
            result["salary_max"] = round(n_max)
            result["salary_avg"] = round((n_min + n_max) / 2)
            result["salary_months"] = months
            result["salary_yearly"] = round(result["salary_avg"] * months)
            result["salary_type"] = "月薪"
            result["salary_valid"] = True
            return result

    # 无法识别
    return result


def add_salary_columns(df: pd.DataFrame) -> pd.DataFrame:
    """为 DataFrame 添加薪资解析列"""
    salary_cols = df["salary"].apply(parse_salary).apply(pd.Series)
    return pd.concat([df, salary_cols], axis=1)
