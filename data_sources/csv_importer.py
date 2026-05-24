"""CSV 导入器：将外部 CSV 数据映射到项目标准字段"""

import os
import pandas as pd
from typing import Optional
from .base_source import BaseSource, STANDARD_COLUMNS, create_empty_df
from .source_config import SourceConfig, CSV_IMPORT_CONFIG


# ── 字段映射表：常见列名 → 标准字段名 ──────────────────────
COLUMN_MAPPING = {
    # job_title
    "岗位名称": "job_title", "职位名称": "job_title", "岗位": "job_title",
    "职位": "job_title", "job_title": "job_title", "title": "job_title",
    "position": "job_title", "岗位名": "job_title", "职位名": "job_title",
    # company
    "公司名称": "company", "公司": "company", "企业": "company",
    "company": "company", "企业名称": "company", "招聘单位": "company",
    # city
    "城市": "city", "工作城市": "city", "工作地点": "city", "地点": "city",
    "city": "city", "地区": "city", "区域": "city",
    # department
    "部门": "department", "department": "department", "所属部门": "department",
    # salary
    "薪资": "salary", "薪资待遇": "salary", "月薪": "salary", "待遇": "salary",
    "salary": "salary", "薪酬": "salary", "年薪": "salary",
    # experience
    "经验": "experience", "工作经验": "experience", "经验要求": "experience",
    "experience": "experience", "工作年限": "experience",
    # education
    "学历": "education", "学历要求": "education", "education": "education",
    "最低学历": "education",
    # skills
    "技能": "skills", "技能要求": "skills", "skills": "skills",
    "技术栈": "skills", "任职要求": "skills", "技术要求": "skills",
    # job_description
    "岗位描述": "job_description", "职位描述": "job_description",
    "job_description": "job_description", "工作内容": "job_description",
    "岗位职责": "job_description", "职责描述": "job_description",
    # job_requirement
    "任职资格": "job_requirement", "岗位要求": "job_requirement",
    "job_requirement": "job_requirement", "招聘要求": "job_requirement",
    # company_size
    "公司规模": "company_size", "company_size": "company_size", "企业规模": "company_size",
    # industry
    "行业": "industry", "industry": "industry", "所属行业": "industry",
    "industry_category": "industry_category",
    # job_direction
    "岗位方向": "job_direction", "方向": "job_direction",
    "job_direction": "job_direction",
    # job_category
    "职能类别": "job_category", "类别": "job_category",
    "job_category": "job_category",
    # publish_time
    "发布时间": "publish_time", "publish_time": "publish_time",
    "发布日期": "publish_time", "日期": "publish_time",
    # job_url
    "链接": "job_url", "岗位链接": "job_url", "url": "job_url",
    "job_url": "job_url", "详情链接": "job_url",
    # source_platform
    "来源": "source_platform", "数据来源": "source_platform",
    "source_platform": "source_platform", "平台": "source_platform",
}


class CsvImporter(BaseSource):
    """
    外部 CSV 导入器。

    自动将常见中文/英文列名映射到项目标准字段。
    """

    def __init__(self, config: SourceConfig = None, csv_path: str = "",
                 encoding: str = "utf-8", column_mapping: dict = None):
        config = config or CSV_IMPORT_CONFIG
        if csv_path:
            config.local_csv_path = csv_path
        config.encoding = encoding
        super().__init__(config)
        self.column_mapping = column_mapping or COLUMN_MAPPING

    def fetch(self) -> Optional[str]:
        """检查 CSV 文件是否存在"""
        path = self.config.local_csv_path
        if not os.path.exists(path):
            print(f"[{self.config.source_name}] 文件不存在: {path}")
            return None
        print(f"[{self.config.source_name}] 找到 CSV: {path}")
        return path

    def parse(self, raw_data: str) -> list:
        """
        读取 CSV 并映射列名。

        参数:
            raw_data: CSV 文件路径

        返回:
            记录列表
        """
        path = raw_data
        try:
            df = pd.read_csv(path, encoding=self.config.encoding)
        except UnicodeDecodeError:
            df = pd.read_csv(path, encoding="utf-8-sig")

        if df.empty:
            return []

        # 列名映射
        rename_map = {}
        for orig_col in df.columns:
            col_lower = orig_col.strip().lower()
            if col_lower in self.column_mapping:
                rename_map[orig_col] = self.column_mapping[col_lower]
            elif orig_col.strip() in self.column_mapping:
                rename_map[orig_col] = self.column_mapping[orig_col.strip()]

        df = df.rename(columns=rename_map)

        # 填充来源信息
        df["source_platform"] = df.get("source_platform", self.config.source_name)
        df["source_type"] = self.config.source_type

        # 转为记录列表
        records = df.to_dict(orient="records")

        # 清理 NaN
        for r in records:
            for k, v in r.items():
                if pd.isna(v):
                    r[k] = ""

        return records


def import_csv_file(csv_path: str, encoding: str = "utf-8",
                    column_mapping: dict = None) -> pd.DataFrame:
    """
    便捷函数：导入单个 CSV 文件。

    参数:
        csv_path: CSV 文件路径
        encoding: 文件编码
        column_mapping: 自定义列名映射（可选）

    返回:
        清洗后的 DataFrame
    """
    config = SourceConfig(
        source_name="imported_jobs",
        source_type="csv_import",
        local_csv_path=csv_path,
        encoding=encoding,
    )
    importer = CsvImporter(config=config, column_mapping=column_mapping)
    return importer.run()
