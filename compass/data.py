# -*- coding: utf-8 -*-
"""Career Compass data access (纯数据层，不依赖 Streamlit，方便测试)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_DATA = _ROOT / "data" / "compass"


@lru_cache(maxsize=1)
def load_directions() -> list[dict]:
    return json.loads((_DATA / "directions.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_majors() -> list[dict]:
    return json.loads((_DATA / "majors.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_courses() -> list[dict]:
    return json.loads((_DATA / "courses.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_major_catalog() -> list[dict]:
    """教育部《普通高等学校本科专业目录（2025年）》：12 门类、93 专业类、845 种专业。"""
    return json.loads((_DATA / "major_catalog_2025.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_graduate_catalog() -> list[dict]:
    """教育部《研究生教育学科专业目录（2022年）》：14 门类、181 个一级学科/专业学位类别。"""
    return json.loads((_DATA / "graduate_catalog_2022.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_occupation_catalog() -> list[dict]:
    """《中华人民共和国职业分类大典（2022年版）》：8 大类、1639 个细类职业。"""
    return json.loads((_DATA / "occupation_catalog_2022.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _indexes():
    bachelor = {m["id"]: m for m in load_major_catalog()}
    graduate = {m["id"]: m for m in load_graduate_catalog()}
    return (
        {d["id"]: d for d in load_directions()},
        {m["id"]: m for m in load_majors()},
        {c["id"]: c for c in load_courses()},
        {**bachelor, **graduate},
    )


def direction_by_id(direction_id: str) -> dict | None:
    return _indexes()[0].get(direction_id)


def major_by_id(major_id: str) -> dict | None:
    return _indexes()[1].get(major_id) or _indexes()[3].get(major_id)


def load_major_options() -> list[dict]:
    """个人画像下拉用：845 个本科专业 + 181 个硕士层次学科专业（40 个带详细画像）。"""
    return load_major_catalog() + load_graduate_catalog()


def course_by_id(course_id: str) -> dict | None:
    return _indexes()[2].get(course_id)


def all_direction_names() -> dict[str, str]:
    return {d["id"]: f'{d["icon"]} {d["name"]}' for d in load_directions()}


def all_major_names() -> dict[str, str]:
    return {m["id"]: m["name"] for m in load_majors()}


def all_skill_names() -> list[str]:
    skills = set()
    for c in load_courses():
        skills.update(c["skills"])
    return sorted(skills)


def all_education_options() -> list[str]:
    return ["大专", "本科", "硕士", "博士"]


def all_interest_options() -> list[str]:
    return sorted({d["category"] for d in load_directions()})


def courses_for_direction(direction_id: str) -> list[dict]:
    return [c for c in load_courses() if direction_id in c.get("directions", [])]
