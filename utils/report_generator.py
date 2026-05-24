"""报告生成模块：生成正式 Markdown 格式的岗位市场分析报告"""

import pandas as pd
from datetime import datetime


def _skill_stats(df: pd.DataFrame):
    """提取技能统计数据"""
    if "skill_tags" not in df.columns:
        return pd.Series(dtype=int), {}
    all_skills = []
    for tags in df["skill_tags"]:
        if isinstance(tags, list):
            all_skills.extend(tags)
        elif isinstance(tags, str):
            all_skills.extend([s.strip() for s in tags.strip("[]").split(",") if s.strip()])
    if not all_skills:
        return pd.Series(dtype=int), {}
    counts = pd.Series(all_skills).value_counts()
    # 技能类别统计
    cat_map = {}
    try:
        from utils.skill_dictionary import get_skill_category
        for s in counts.index:
            cat = get_skill_category(s)
            cat_map.setdefault(cat, []).append(s)
    except Exception:
        pass
    return counts, cat_map


def _fmt_salary(val):
    """格式化薪资数值"""
    if pd.isna(val):
        return "暂无"
    return f"¥{int(val):,}"


def _table(headers: list, rows: list) -> str:
    """生成 Markdown 三线表"""
    lines = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|" + "|".join(["------"] * len(headers)) + "|")
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _section_salary(sal_df, salary_col):
    """薪资分析段落"""
    if sal_df.empty:
        return "暂无有效薪资数据。"

    avg = int(sal_df[salary_col].mean())
    med = int(sal_df[salary_col].median())
    mx = int(sal_df[salary_col].max())
    mn = int(sal_df[salary_col].min())
    std = int(sal_df[salary_col].std())

    parts = [
        f"在 {len(sal_df)} 个有效薪资岗位中，平均月薪为 **{_fmt_salary(avg)}**，"
        f"中位数为 **{_fmt_salary(med)}**，"
        f"薪资区间为 {_fmt_salary(mn)} ~ {_fmt_salary(mx)}，"
        f"标准差为 {_fmt_salary(std)}。"
    ]

    if avg > med * 1.15:
        parts.append("平均值显著高于中位数，说明高薪岗位拉高了整体均值，薪资分布呈右偏态。")
    elif med > avg * 1.05:
        parts.append("中位数略高于平均值，薪资分布较为集中。")
    else:
        parts.append("平均值与中位数接近，薪资分布相对均匀。")

    return "".join(parts)


def _section_salary_by_industry(sal_df, salary_col):
    """行业薪资对比段落"""
    if sal_df.empty or "industry_category" not in sal_df.columns:
        return ""

    ind_sal = sal_df.groupby("industry_category").agg(
        avg=(salary_col, "mean"),
        med=(salary_col, "median"),
        count=(salary_col, "count"),
    ).sort_values("avg", ascending=False)

    if ind_sal.empty:
        return ""

    lines = ["\n### 按行业对比\n"]
    lines.append(_table(
        ["行业大类", "平均月薪", "中位数月薪", "样本数"],
        [[name, _fmt_salary(row["avg"]), _fmt_salary(row["med"]), int(row["count"])]
         for name, row in ind_sal.iterrows()]
    ))

    top = ind_sal.iloc[0]
    bot = ind_sal.iloc[-1]
    if len(ind_sal) > 1:
        lines.append(f"\n{ind_sal.index[0]} 平均薪资最高（{_fmt_salary(top['avg'])}），"
                      f"{ind_sal.index[-1]} 相对较低（{_fmt_salary(bot['avg'])}）。")

    return "\n".join(lines)


def _section_salary_by_city(sal_df, salary_col):
    """城市薪资对比段落"""
    if sal_df.empty:
        return ""

    city_sal = sal_df.groupby("city").agg(
        avg=(salary_col, "mean"),
        count=(salary_col, "count"),
    ).sort_values("avg", ascending=False).head(8)

    if city_sal.empty or len(city_sal) < 2:
        return ""

    lines = ["\n### 按城市对比\n"]
    lines.append(_table(
        ["城市", "平均月薪", "样本数"],
        [[name, _fmt_salary(row["avg"]), int(row["count"])]
         for name, row in city_sal.iterrows()]
    ))
    return "\n".join(lines)


def _section_salary_by_direction(sal_df, salary_col):
    """方向薪资对比段落"""
    if sal_df.empty:
        return ""

    dir_sal = sal_df.groupby("job_direction").agg(
        avg=(salary_col, "mean"),
        count=(salary_col, "count"),
    ).sort_values("avg", ascending=False).head(10)

    if dir_sal.empty or len(dir_sal) < 2:
        return ""

    lines = ["\n### 按岗位方向对比\n"]
    lines.append(_table(
        ["岗位方向", "平均月薪", "样本数"],
        [[name, _fmt_salary(row["avg"]), int(row["count"])]
         for name, row in dir_sal.iterrows()]
    ))
    return "\n".join(lines)


def generate_report(df: pd.DataFrame) -> str:
    """
    生成完整 Markdown 格式的岗位市场分析报告。

    参数:
        df: 筛选后的岗位数据 DataFrame

    返回:
        Markdown 报告字符串
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    salary_col = "salary_avg" if "salary_avg" in df.columns else None

    # ── 空数据处理 ──
    if df.empty:
        return f"""# Career Radar 岗位市场分析报告

> 生成时间：{now}

---

本报告基于当前筛选条件生成，**暂无匹配数据**。请调整筛选条件后重新生成。

---

*Career Radar — 数据驱动的职业决策工具*
"""

    total = len(df)
    city_count = df["city"].nunique()
    direction_count = df["job_direction"].nunique()
    company_count = df["company"].nunique()
    industry_count = df["industry_category"].nunique() if "industry_category" in df.columns else 0
    sal_df = df[df[salary_col].notna()].copy() if salary_col else pd.DataFrame()

    # ── 报告头部 ──
    report_parts = [
        f"# Career Radar 岗位市场分析报告",
        "",
        f"> **生成时间**：{now}  ",
        f"> **数据规模**：{total} 个岗位 | {city_count} 个城市 | {direction_count} 个方向 | {company_count} 家公司  ",
        f"> **行业覆盖**：{industry_count} 个行业大类",
        "",
        "---",
        "",
    ]

    # ── 一、项目简介 ──
    report_parts.append("""## 一、项目简介

Career Radar 是一个数据驱动的岗位市场分析与求职辅助平台，旨在通过对招聘数据的系统化分析，帮助求职者了解市场趋势、明确技能需求、制定职业规划。本报告基于平台采集的岗位数据，从行业分布、城市格局、薪资水平、技能需求等多个维度进行深入分析，为求职决策提供数据支撑。

""")

    # ── 二、数据概况 ──
    report_parts.append("## 二、数据概况\n")
    skill_counts, cat_map = _skill_stats(df)
    skill_count = len(skill_counts) if not skill_counts.empty else 0
    avg_skills = df["skill_count"].mean() if "skill_count" in df.columns else 0

    report_parts.append(_table(
        ["指标", "数值"],
        [
            ["总岗位数", f"{total}"],
            ["覆盖城市", f"{city_count}"],
            ["行业大类", f"{industry_count}"],
            ["岗位方向", f"{direction_count}"],
            ["涉及公司", f"{company_count}"],
            ["涉及技能", f"{skill_count} 种"],
            ["平均技能要求/岗", f"{avg_skills:.1f} 个" if avg_skills else "暂无"],
        ]
    ))

    source_dist = df["source_platform"].value_counts() if "source_platform" in df.columns else pd.Series(dtype=int)
    if not source_dist.empty:
        report_parts.append("\n**数据来源分布：** " + "、".join(
            [f"{name} {cnt}条" for name, cnt in source_dist.items()]
        ))

    report_parts.append("\n")

    # ── 三、行业分布 ──
    report_parts.append("## 三、行业分布\n")
    if "industry_category" in df.columns:
        ind_counts = df["industry_category"].value_counts()
        if not ind_counts.empty:
            report_parts.append(_table(
                ["行业大类", "岗位数", "占比"],
                [[name, cnt, f"{cnt/total*100:.1f}%"] for name, cnt in ind_counts.items()]
            ))
            top_ind = ind_counts.index[0]
            top_pct = ind_counts.iloc[0] / total * 100
            report_parts.append(f"\n**{top_ind}** 以 {ind_counts.iloc[0]} 个岗位（{top_pct:.1f}%）占据主导地位，"
                                f"反映了当前市场的行业需求热点。")
            if len(ind_counts) > 1:
                others = [f"{name}（{cnt}个）" for name, cnt in ind_counts.items() if name != top_ind][:3]
                report_parts.append(f"其他主要行业包括：{'、'.join(others)}等。")
    else:
        report_parts.append("暂无行业分类数据。")
    report_parts.append("\n")

    # ── 四、城市岗位分布 ──
    report_parts.append("## 四、城市岗位分布\n")
    city_counts = df["city"].value_counts().head(10)
    if not city_counts.empty:
        report_parts.append(_table(
            ["排名", "城市", "岗位数", "占比"],
            [[str(i), city, cnt, f"{cnt/total*100:.1f}%"]
             for i, (city, cnt) in enumerate(city_counts.items(), 1)]
        ))
        top_city = city_counts.index[0]
        report_parts.append(f"\n**{top_city}** 以 {city_counts.iloc[0]} 个岗位领跑，"
                            f"是当前数据集中最主要的人才需求城市。")
        if len(city_counts) >= 3:
            report_parts.append(f"前三名城市合计占比 "
                                f"{sum(city_counts.iloc[:3])/total*100:.1f}%，"
                                f"人才需求高度集中于头部城市。")
    else:
        report_parts.append("暂无城市数据。")
    report_parts.append("\n")

    # ── 五、薪资分析 ──
    report_parts.append("## 五、薪资分析\n")
    if not sal_df.empty:
        report_parts.append("### 整体薪资概况\n")
        report_parts.append(_section_salary(sal_df, salary_col))
        report_parts.append("\n")

        report_parts.append(_section_salary_by_industry(sal_df, salary_col))
        report_parts.append("\n")

        report_parts.append(_section_salary_by_city(sal_df, salary_col))
        report_parts.append("\n")

        report_parts.append(_section_salary_by_direction(sal_df, salary_col))
        report_parts.append("\n")
    else:
        report_parts.append("暂无有效薪资数据。\n\n")

    # ── 六、学历和经验要求 ──
    report_parts.append("## 六、学历和经验要求\n")

    if "education" in df.columns and df["education"].notna().any():
        report_parts.append("### 学历要求分布\n")
        edu_counts = df["education"].value_counts()
        report_parts.append(_table(
            ["学历要求", "岗位数", "占比"],
            [[edu, cnt, f"{cnt/total*100:.1f}%"] for edu, cnt in edu_counts.items()]
        ))
        top_edu = edu_counts.index[0]
        report_parts.append(f"\n多数岗位要求 **{top_edu}** 学历（{edu_counts.iloc[0]} 个，"
                            f"{edu_counts.iloc[0]/total*100:.1f}%）。")
        if not sal_df.empty and "education" in sal_df.columns:
            edu_sal = sal_df.groupby("education")[salary_col].mean().sort_values(ascending=False)
            if len(edu_sal) >= 2:
                report_parts.append(f"从薪资角度看，{edu_sal.index[0]} 学历平均薪资最高"
                                    f"（{_fmt_salary(edu_sal.iloc[0])}），"
                                    f"{edu_sal.index[-1]} 最低（{_fmt_salary(edu_sal.iloc[-1])}）。")
        report_parts.append("\n")

    if "experience" in df.columns and df["experience"].notna().any():
        report_parts.append("### 经验要求分布\n")
        exp_counts = df["experience"].value_counts()
        report_parts.append(_table(
            ["经验要求", "岗位数", "占比"],
            [[exp, cnt, f"{cnt/total*100:.1f}%"] for exp, cnt in exp_counts.items()]
        ))
        top_exp = exp_counts.index[0]
        report_parts.append(f"\n**{top_exp}** 经验要求最为普遍（{exp_counts.iloc[0]} 个）。")
        if not sal_df.empty and "experience" in sal_df.columns:
            exp_sal = sal_df.groupby("experience")[salary_col].mean().sort_values(ascending=False)
            if len(exp_sal) >= 2:
                report_parts.append(f"经验与薪资正相关：{exp_sal.index[0]} 平均 {_fmt_salary(exp_sal.iloc[0])}，"
                                    f"{exp_sal.index[-1]} 平均 {_fmt_salary(exp_sal.iloc[-1])}。")
        report_parts.append("\n")
    else:
        report_parts.append("暂无学历和经验数据。\n\n")

    # ── 七、岗位方向分析 ──
    report_parts.append("## 七、岗位方向分析\n")
    dir_counts = df["job_direction"].value_counts()
    if not dir_counts.empty:
        report_parts.append(_table(
            ["岗位方向", "岗位数", "占比"],
            [[d, cnt, f"{cnt/total*100:.1f}%"] for d, cnt in dir_counts.head(15).items()]
        ))
        top_dirs = dir_counts.head(3)
        report_parts.append(f"\n岗位方向 Top3 为 **{'、'.join(top_dirs.index.tolist())}**，"
                            f"合计占比 {top_dirs.sum()/total*100:.1f}%。")

        # 各行业下的热门方向
        if "industry_category" in df.columns:
            report_parts.append("\n### 各行业热门方向\n")
            for ind in df["industry_category"].value_counts().head(5).index:
                ind_dirs = df[df["industry_category"] == ind]["job_direction"].value_counts().head(3)
                if not ind_dirs.empty:
                    report_parts.append(f"- **{ind}**：{'、'.join(ind_dirs.index.tolist())}")
        report_parts.append("\n")
    else:
        report_parts.append("暂无岗位方向数据。\n\n")

    # ── 八、技能需求分析 ──
    report_parts.append("## 八、技能需求分析\n")
    if not skill_counts.empty:
        report_parts.append("### 高频技能 Top15\n")
        report_parts.append(_table(
            ["排名", "技能", "出现次数", "需求率"],
            [[str(i), s, cnt, f"{cnt/total*100:.1f}%"]
             for i, (s, cnt) in enumerate(skill_counts.head(15).items(), 1)]
        ))

        report_parts.append(f"\n**{skill_counts.index[0]}** 是出现频率最高的技能"
                            f"（{skill_counts.iloc[0]} 次，需求率 {skill_counts.iloc[0]/total*100:.1f}%），"
                            f"是当前市场的核心技能。")

        # 技能类别分析
        if cat_map:
            report_parts.append("\n### 技能类别分布\n")
            cat_summary = sorted(
                [(cat, len(skills), sum(skill_counts.get(s, 0) for s in skills))
                 for cat, skills in cat_map.items()],
                key=lambda x: x[2], reverse=True
            )
            report_parts.append(_table(
                ["技能类别", "技能种类", "总出现次数"],
                [[cat, f"{n_skills}", f"{n_total}"]
                 for cat, n_skills, n_total in cat_summary[:8]]
            ))
            if cat_summary:
                report_parts.append(f"\n**{cat_summary[0][0]}** 类别涵盖的技能种类最多、需求最广，"
                                    f"是当前市场的核心技术领域。")
        report_parts.append("\n")
    else:
        report_parts.append("暂无技能数据。\n\n")

    # ── 九、高薪岗位 Top10 ──
    report_parts.append("## 九、高薪岗位 Top10\n")
    if not sal_df.empty:
        top10 = sal_df.nlargest(10, salary_col)
        report_parts.append(_table(
            ["排名", "岗位名称", "公司", "城市", "薪资", "方向"],
            [[str(i), row["job_title"], row["company"],
              row["city"], row.get("salary", ""), row.get("job_direction", "")]
             for i, (_, row) in enumerate(top10.iterrows(), 1)]
        ))
        if len(top10) >= 3:
            report_parts.append(f"\n薪资前三的岗位来自 "
                                f"{'、'.join(top10['city'].head(3).tolist())}，"
                                f"均属于高薪行业领域。")
        report_parts.append("\n")
    else:
        report_parts.append("暂无薪资数据，无法生成高薪岗位排行。\n\n")

    # ── 十、求职建议 ──
    report_parts.append("""## 十、求职建议

基于以上数据分析，为求职者提供以下建议：

1. **技能优先级**：市场最需求的技能是求职的核心竞争力。建议优先掌握高频出现的 Top5 技能，再根据目标方向补充细分技能。
2. **行业选择**：不同行业的需求规模和薪资水平差异明显。建议结合自身专业背景和行业发展趋势，选择增长潜力大的行业。
3. **城市策略**：一线城市岗位机会最多，但竞争也最激烈。新一线城市（如杭州、成都、武汉）的岗位增速较快，值得重点关注。
4. **薪资定位**：薪资与学历、经验正相关。在谈判前，应了解目标岗位的薪资中位数和区间分布，做到心中有数。
5. **方向深耕**：选定一个细分方向后，建议深耕该方向的核心技能栈，避免"样样通、样样松"。
6. **持续学习**：技术岗位的技术栈更新速度快，建议保持学习习惯，关注行业前沿动态。

""")

    # ── 十一、项目局限性 ──
    report_parts.append("""## 十一、项目局限性

本报告存在以下局限性，读者在参考时需注意：

1. **数据样本有限**：当前数据为示例数据，规模较小，统计结论的代表性有限。
2. **时间维度单一**：数据为静态快照，无法反映岗位需求的时间变化趋势。
3. **薪资数据精度**：部分岗位薪资为区间估算值，实际薪资可能因公司、谈判等因素有所偏差。
4. **技能提取局限**：基于关键词匹配的技能提取可能遗漏部分非标准表述的技能要求。
5. **行业分类粗粒度**：行业大类分类较为宽泛，细分行业的差异未能充分体现。

""")

    # ── 十二、后续扩展方向 ──
    report_parts.append("""## 十二、后续扩展方向

1. **接入真实数据源**：对接主流招聘平台 API，实现数据自动采集与更新
2. **时间序列分析**：追踪岗位需求变化趋势，识别新兴方向和衰退领域
3. **简历智能匹配**：基于用户简历自动匹配岗位，提供个性化推荐
4. **地域深度分析**：细化到区县级别，分析产业园区和人才聚集效应
5. **竞品薪资对标**：支持同行业、同岗位的跨公司薪资对比
6. **职业路径规划**：基于历史数据推演岗位晋升路径和技能成长曲线

""")

    report_parts.append("---\n")
    report_parts.append("*Career Radar v1.0 — 数据驱动的职业决策工具 | 报告仅供参考*\n")

    return "\n".join(report_parts)
