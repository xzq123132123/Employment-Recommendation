# -*- coding: utf-8 -*-
"""个人画像：学历、专业、已学课程、技能与兴趣。"""
from __future__ import annotations

import streamlit as st

from compass.data import (all_interest_options, all_skill_names, course_by_id, direction_by_id, load_courses,
                           load_directions, load_graduate_catalog, load_major_catalog, load_major_options, major_by_id)
from compass.engine import profile_completeness, summary_line
from compass.progress import record_completion
from compass.state import get_profile, reset_profile, save_profile, set_selected_direction
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("个人画像", "🧑‍🎓")
sidebar_profile()

compact_header("CAREER COMPASS · 个人画像", "🧑‍🎓 个人画像",
               "把你现在的位置和想去的岗位告诉 Career Compass：学历、专业、期望岗位、已学课程与技能。推荐引擎和 AI 智能体会据此为你规划路线。",
               ["🎓 1026 个专业可选", "🎯 325 个期望岗位可选", "⚡ 实时计算推荐"])

profile = get_profile()
majors = load_major_options()
directions = load_directions()
dir_labels = {d["id"]: f"{d.get('icon', '🎯')} {d['name']} · {d.get('category', '')}" for d in directions}
courses = load_courses()
major_names = {m["id"]: m["name"] for m in majors}
major_index = next((i for i, m in enumerate(majors) if m["id"] == profile.get("major_id")), 0)
edu_options = ["大专", "本科", "硕士", "博士"]
edu_index = edu_options.index(profile.get("education", "本科")) if profile.get("education") in edu_options else 1


def _course_label(cid: str) -> str:
    c = course_by_id(cid) or {}
    stage = {1: "基础", 2: "核心", 3: "项目", 4: "求职"}.get(c.get("stage", 2), "学习")
    return f"{c.get('name', cid)} · {stage} · {c.get('hours', 0)}学时"


with st.container(border=True):
    _step1, _step2, _step3 = st.tabs(["1️⃣ 学历与期望岗位", "2️⃣ 已学课程与技能", "3️⃣ 兴趣与时间"])
    with _step1:
        st.markdown("#### 🎓 学历与专业")
        c1, c2 = st.columns([1, 3])
        with c1:
            education = st.selectbox("最高学历", edu_options, index=edu_index)
        with c2:
            major_id = st.selectbox("专业", options=[m["id"] for m in majors], index=major_index,
                                    format_func=lambda x: major_names[x])
        st.caption(f"共 {len(majors)} 个专业可选：本科 {len(load_major_catalog())} 个（教育部 2025 本科专业目录）+ 硕士 {len(load_graduate_catalog())} 个（研究生教育学科专业目录 2022）。其中 40 个有详细画像，其余按所属专业类给出启发式方向适配。")

        current_major = major_by_id(major_id)
        st.caption(f"**{current_major['name']}** ｜ {current_major['category']} ｜ {current_major['degree']} ｜ {current_major['summary']}")
        if not current_major.get("detailed"):
            st.warning("这个专业暂无专属详细画像：方向分数按所属专业类做了启发式估算，学习路线请先参考推荐方向。")
        major_core = current_major.get("core_course_ids", [])

        st.markdown("#### 🎯 期望岗位（可选）")
        target_default = [did for did in (profile.get("target_directions") or []) if did in dir_labels]
        target_directions = st.multiselect(
            "你想从事的岗位方向（支持搜索，最多选 3 个）",
            options=[d["id"] for d in directions],
            default=target_default,
            max_selections=3,
            format_func=lambda x: dir_labels[x],
            placeholder="搜索并选择你想工作的岗位（如：智能体开发工程师、全栈开发工程师、产品经理…）",
            help="选择后，推荐列表、学习路线和 AI 智能体会优先围绕你的期望岗位做差距拆解与规划。",
            key="profile_target_directions",
        )

    with _step2:
        st.markdown("#### 📚 你学过的内容")
        learned_default = [c for c in profile.get("learned_courses", []) if course_by_id(c)]
        learned_courses = st.multiselect(
            "已学课程（可多选，搜索课名）",
            options=[c["id"] for c in courses],
            default=learned_default,
            format_func=_course_label,
            help="选择你已经学过的课程，系统会把课程对应的技能计入「已有基础」。",
        )
        if major_core:
            st.caption("本专业常见核心课：" + "、".join(course_by_id(x)["name"] for x in major_core if course_by_id(x)))

        skills = st.multiselect(
            "自评技能（可多选，可选课程外的技能）",
            options=all_skill_names(),
            default=[s for s in profile.get("skills", []) if s in all_skill_names()],
            help="这些是你认为自己已经掌握的技能。",
        )

    with _step3:
        st.markdown("#### 🎯 兴趣与时间")
        interests = st.multiselect("感兴趣的方向类别", options=all_interest_options(),
                                   default=[x for x in profile.get("interests", []) if x in all_interest_options()],
                                   help="可多选；不选则按中性处理。")
        c3, c4 = st.columns(2)
        with c3:
            weekly_hours = st.slider("每周可投入学习时间（小时）", 1, 40, int(profile.get("weekly_hours", 10)))
        with c4:
            target_weeks = st.slider("目标周期（周）", 4, 52, int(profile.get("target_weeks", 12)))

    _save_label = "🗺️ 保存画像并直接规划学习路线" if target_directions else "🧭 保存画像并推荐匹配岗位"
    submitted = st.button(_save_label, type="primary", width="stretch", key="profile_save_btn")

if submitted:
    if not learned_courses and not skills:
        st.session_state["_profile_empty_warn"] = True
    new_profile = {
        "education": education,
        "major_id": major_id,
        "learned_courses": learned_courses,
        "skills": skills,
        "interests": interests,
        "target_directions": target_directions,
        "weekly_hours": weekly_hours,
        "target_weeks": target_weeks,
    }
    prev_learned = set(profile.get("learned_courses", []))
    save_profile(new_profile)
    for _cid in set(learned_courses) - prev_learned:
        record_completion(_cid)
    st.session_state["cc_flow_profile_saved"] = True
    if target_directions:
        set_selected_direction(target_directions[0])
        st.session_state["cc_flow_direction_chosen"] = True
        st.session_state["_profile_route_flash"] = True
        st.switch_page("pages/3_学习路线.py")
    else:
        st.session_state["_profile_saved_flash"] = True
        st.switch_page("pages/2_就业方向推荐.py")

st.markdown("---")
st.markdown("### 📌 当前画像")
p = get_profile()
m = major_by_id(p.get("major_id", ""))
target_names = [direction_by_id(did)["name"] for did in (p.get("target_directions") or []) if direction_by_id(did)]
a, b, c, d_col = st.columns(4)
a.metric("学历 · 专业", f"{p.get('education', '—')} · {m['name'] if m else '—'}")
b.metric("期望岗位", target_names[0] + (f" 等{len(target_names)}个" if len(target_names) > 1 else "") if target_names else "未指定")
c.metric("已学课程", f"{len(p.get('learned_courses', []))} 门")
d_col.metric("画像完整度", f"{profile_completeness(p)}%")
st.progress(profile_completeness(p) / 100)
st.caption(summary_line(p))

col_a, col_b = st.columns(2)
with col_a:
    if st.button("✨ 载入示例画像：计算机科学与技术 · 本科", width="stretch"):
        reset_profile()
        st.rerun()
with col_b:
    st.caption("示例画像内置了计算机科学与技术本科的常见已学课程，方便你直接看推荐效果。")
