"""数据清洗模块：标准化各字段并调用子模块完成清洗"""

import pandas as pd
from .salary_parser import add_salary_columns
from .skill_extractor import add_skill_columns
from .industry_classifier import add_industry_category
from .job_classifier import add_job_direction


def standardize_city(city: str) -> str:
    """城市字段标准化"""
    if not isinstance(city, str):
        return "未知"
    city = city.strip()
    # 常见城市别名映射
    city_map = {
        "北京": "北京", "上海市": "上海", "深圳": "深圳",
        "杭州": "杭州", "广州": "广州", "成都": "成都",
        "南京": "南京", "武汉": "武汉", "西安": "西安",
        "苏州": "苏州", "长沙": "长沙", "重庆": "重庆",
    }
    for standard, alias in city_map.items():
        if alias in city:
            return standard
    return city


def standardize_experience(exp: str) -> str:
    """经验字段标准化"""
    if not isinstance(exp, str):
        return "不限"
    exp = exp.strip()
    if "应届" in exp or "实习" in exp:
        return "在校/应届"
    if "不限" in exp:
        return "不限"
    return exp


def standardize_education(edu: str) -> str:
    """学历字段标准化"""
    if not isinstance(edu, str):
        return "不限"
    edu = edu.strip()
    if "博士" in edu:
        return "博士"
    if "硕士" in edu:
        return "硕士"
    if "本科" in edu:
        return "本科"
    if "大专" in edu or "专科" in edu:
        return "大专"
    return edu


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    完整数据清洗流程：
    1. 薪资标准化
    2. 城市字段标准化
    3. 经验字段标准化
    4. 学历字段标准化
    5. 技能字段标准化
    6. 岗位方向补全
    7. 行业大类补全
    """
    if df.empty:
        return df

    df = df.copy()

    # 1. 薪资标准化
    df = add_salary_columns(df)

    # 2. 城市标准化
    df["city"] = df["city"].apply(standardize_city)

    # 3. 经验标准化
    df["experience"] = df["experience"].apply(standardize_experience)

    # 4. 学历标准化
    df["education"] = df["education"].apply(standardize_education)

    # 5. 技能抽取
    df = add_skill_columns(df)

    # 6. 岗位方向补全
    df = add_job_direction(df)

    # 7. 行业大类补全
    df = add_industry_category(df)

    # 确保 publish_time 为日期类型
    if "publish_time" in df.columns:
        df["publish_time"] = pd.to_datetime(df["publish_time"], errors="coerce")

    return df
