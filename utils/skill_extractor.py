"""技能抽取模块：从岗位名称和技能要求中提取技能标签及类别"""

import re
import pandas as pd
from .skill_dictionary import SKILL_DICTIONARY, get_skill_category


def extract_skills(text: str) -> list:
    """
    从文本中提取技能标签。

    参数:
        text: 岗位名称或技能要求文本

    返回:
        匹配到的标准技能名称列表
    """
    if not isinstance(text, str) or not text.strip():
        return []

    text_lower = text.lower()
    matched = []

    for skill_name, keywords in SKILL_DICTIONARY.items():
        for kw in keywords:
            if len(kw) <= 2:
                pattern = r"(?:^|[,，/\s;；|])(" + re.escape(kw) + r")(?:$|[,，/\s;；|])"
                if re.search(pattern, text_lower):
                    if skill_name not in matched:
                        matched.append(skill_name)
                    break
            else:
                if kw in text_lower:
                    if skill_name not in matched:
                        matched.append(skill_name)
                    break

    return matched


def extract_skill_categories(skill_tags: list) -> list:
    """
    根据技能标签列表提取涉及的技能类别（去重、保序）。

    参数:
        skill_tags: 技能标签列表

    返回:
        技能类别列表
    """
    if not skill_tags:
        return []
    categories = []
    for skill in skill_tags:
        cat = get_skill_category(skill)
        if cat not in categories:
            categories.append(cat)
    return categories


def add_skill_columns(df: pd.DataFrame) -> pd.DataFrame:
    """为 DataFrame 添加技能抽取列：skill_tags, skill_categories, skill_count"""
    combined = df["job_title"].fillna("") + " " + df["skills"].fillna("")
    df["skill_tags"] = combined.apply(extract_skills)
    df["skill_categories"] = df["skill_tags"].apply(extract_skill_categories)
    df["skill_count"] = df["skill_tags"].apply(len)
    return df
