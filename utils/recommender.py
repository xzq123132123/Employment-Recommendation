"""岗位推荐模块：多维度评分推荐，含方向感知补技能建议"""

import pandas as pd

# ── 方向→核心技能映射（用于补技能建议） ──────────────────────
DIRECTION_CORE_SKILLS = {
    "大模型": ["RAG", "Agent", "LangChain", "LoRA", "SFT", "RLHF", "DPO", "Prompt Engineering", "LLM微调", "vLLM"],
    "计算机视觉": ["OpenCV", "YOLO", "图像分割", "目标检测", "OCR", "图像处理", "SAM"],
    "自然语言处理": ["NLP", "文本分类", "信息抽取", "知识图谱", "命名实体识别", "文本生成"],
    "多模态": ["CLIP", "VLM", "Diffusion", "Stable Diffusion", "多模态", "图文理解"],
    "AI工程化": ["Docker", "Kubernetes", "FastAPI", "vLLM", "TensorRT", "CUDA", "模型部署", "推理优化"],
    "AI产品": ["需求分析", "产品设计", "项目管理", "用户研究"],
    "数据分析": ["SQL", "pandas", "数据可视化", "Tableau", "BI", "Excel", "特征工程"],
    "后端开发": ["Docker", "FastAPI", "Flask", "Django", "Redis", "MySQL", "PostgreSQL"],
    "算法工程": ["机器学习", "深度学习", "特征工程", "推荐系统", "XGBoost"],
}


def calc_skill_score(user_skills: list, job_skills: list) -> float:
    """计算技能匹配度（0-1）"""
    if not job_skills:
        return 0.5
    matched = set(user_skills) & set(job_skills)
    return len(matched) / len(job_skills)


def calc_city_score(user_city: str, job_city: str) -> float:
    """城市匹配度"""
    if not user_city or not job_city:
        return 0.5
    return 1.0 if user_city == job_city else 0.0


def calc_direction_score(user_direction: str, job_direction: str) -> float:
    """方向匹配度"""
    if not user_direction or user_direction == "不限":
        return 0.5
    return 1.0 if user_direction == job_direction else 0.0


def calc_experience_score(user_exp: str, job_exp: str) -> float:
    """经验匹配度"""
    exp_order = {"在校/应届": 0, "不限": 0, "1-3年": 1, "3-5年": 2, "5-10年": 3, "10年以上": 4}
    user_level = exp_order.get(user_exp, 1)
    job_level = exp_order.get(job_exp, 1)
    if job_level == 0:
        return 1.0
    diff = abs(user_level - job_level)
    if diff == 0:
        return 1.0
    elif diff == 1:
        return 0.6
    else:
        return 0.2


def calc_education_score(user_edu: str, job_edu: str) -> float:
    """学历匹配度"""
    edu_order = {"不限": 0, "大专": 1, "本科": 2, "硕士": 3, "博士": 4}
    user_level = edu_order.get(user_edu, 2)
    job_level = edu_order.get(job_edu, 0)
    if job_level == 0:
        return 1.0
    if user_level >= job_level:
        return 1.0
    elif user_level == job_level - 1:
        return 0.5
    else:
        return 0.1


def generate_reason(row: dict, matched: list, missing: list, s_skill: float, s_city: float, s_direction: float) -> str:
    """生成个性化推荐理由"""
    reasons = []

    if s_skill >= 0.8:
        reasons.append("技能高度匹配")
    elif s_skill >= 0.5:
        reasons.append("技能较为匹配")
    elif matched:
        reasons.append(f"已有 {len(matched)} 项技能符合")

    if s_city >= 1.0:
        reasons.append("城市符合预期")

    if s_direction >= 1.0:
        reasons.append("方向完全对口")

    if not missing:
        reasons.append("技能无短板")
    elif len(missing) <= 2:
        reasons.append("技能缺口小")

    if not reasons:
        reasons.append("综合评分较高")

    return "；".join(reasons) + "。"


def get_direction_skill_suggestion(direction: str, missing_skills: list) -> str:
    """
    根据目标方向和缺失技能，给出针对性补技能建议。

    参数:
        direction: 目标岗位方向
        missing_skills: 缺失技能列表

    返回:
        建议字符串
    """
    if not missing_skills:
        return "您已具备该岗位的全部技能要求！"

    # 获取该方向的核心技能
    core_skills = DIRECTION_CORE_SKILLS.get(direction, [])
    if not core_skills:
        # 通用建议
        return f"建议优先补充：{'、'.join(missing_skills[:5])}"

    # 找出缺失的核心技能
    missing_core = [s for s in missing_skills if s in core_skills]
    missing_other = [s for s in missing_skills if s not in core_skills]

    parts = []
    if missing_core:
        parts.append(f"该方向核心技能缺口：{'、'.join(missing_core[:4])}")
    if missing_other:
        parts.append(f"其他建议补充：{'、'.join(missing_other[:3])}")

    if not parts:
        return f"建议补充：{'、'.join(missing_skills[:5])}"

    return "；".join(parts) + "。"


def recommend_jobs(
    df: pd.DataFrame,
    user_skills: list,
    user_city: str = "",
    user_direction: str = "不限",
    user_exp: str = "3-5年",
    user_edu: str = "本科",
    min_salary: int = 0,
    top_n: int = 10,
) -> pd.DataFrame:
    """
    岗位推荐主函数。

    参数:
        df: 岗位数据 DataFrame
        user_skills: 用户技能列表
        user_city: 期望城市
        user_direction: 期望岗位方向
        user_exp: 用户经验
        user_edu: 用户学历
        min_salary: 最低期望月薪（元），0 表示不限
        top_n: 返回数量

    返回:
        推荐结果 DataFrame
    """
    if df.empty:
        return pd.DataFrame()

    results = []
    for _, row in df.iterrows():
        # 最低薪资过滤
        salary_avg = row.get("salary_avg")
        if min_salary > 0 and pd.notna(salary_avg) and salary_avg < min_salary:
            continue

        # 岗位技能
        job_skills = row.get("skill_tags", [])
        if isinstance(job_skills, str):
            job_skills = [s.strip() for s in job_skills.strip("[]").split(",") if s.strip()]

        # 各维度分数
        s_skill = calc_skill_score(user_skills, job_skills)
        s_city = calc_city_score(user_city, str(row.get("city", "")))
        s_direction = calc_direction_score(user_direction, str(row.get("job_direction", "")))
        s_exp = calc_experience_score(user_exp, str(row.get("experience", "")))
        s_edu = calc_education_score(user_edu, str(row.get("education", "")))

        # 加权总分
        total = (
            s_skill * 0.50
            + s_city * 0.15
            + s_direction * 0.20
            + s_exp * 0.10
            + s_edu * 0.05
        )

        matched_skills = sorted(set(user_skills) & set(job_skills))
        missing_skills = sorted(set(job_skills) - set(user_skills))
        job_direction = str(row.get("job_direction", ""))

        results.append({
            "job_title": row.get("job_title", ""),
            "company": row.get("company", ""),
            "city": row.get("city", ""),
            "salary": row.get("salary", ""),
            "salary_avg": salary_avg,
            "job_url": row.get("job_url", ""),
            "experience": row.get("experience", ""),
            "education": row.get("education", ""),
            "job_direction": job_direction,
            "skill_tags": job_skills,
            "total_score": round(total, 3),
            "skill_score": round(s_skill, 3),
            "city_score": round(s_city, 3),
            "direction_score": round(s_direction, 3),
            "exp_score": round(s_exp, 3),
            "edu_score": round(s_edu, 3),
            "matched_skills": matched_skills,
            "missing_skills": missing_skills,
            "reason": generate_reason({}, matched_skills, missing_skills, s_skill, s_city, s_direction),
            "skill_suggestion": get_direction_skill_suggestion(job_direction, missing_skills),
        })

    if not results:
        return pd.DataFrame()

    result_df = pd.DataFrame(results)
    result_df = result_df.sort_values("total_score", ascending=False).head(top_n)
    result_df = result_df.reset_index(drop=True)
    result_df.index = result_df.index + 1
    return result_df


# 保留旧接口兼容
def get_skill_suggestion(missing_skills: list) -> str:
    """根据缺失技能生成学习建议（通用版）"""
    return get_direction_skill_suggestion("", missing_skills)
