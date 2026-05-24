"""数据源基类：定义统一的采集 → 解析 → 标准化 → 清洗流程"""

import os
import time
import pandas as pd
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from .source_config import SourceConfig, PROCESSED_DIR

# ── 统一输出字段 ──────────────────────────────────────────────
STANDARD_COLUMNS = [
    "job_title",
    "company",
    "city",
    "department",
    "salary",
    "experience",
    "education",
    "skills",
    "job_description",
    "job_requirement",
    "company_size",
    "industry_category",
    "industry",
    "job_direction",
    "job_category",
    "publish_time",
    "job_url",
    "source_platform",
    "source_type",
    "crawl_time",
]


def create_empty_df() -> pd.DataFrame:
    """创建包含标准字段的空 DataFrame"""
    return pd.DataFrame(columns=STANDARD_COLUMNS)


class BaseSource(ABC):
    """
    数据源基类。

    子类需实现：
        fetch()  — 获取原始数据（HTML 文本 / CSV 路径 / API 响应）
        parse()  — 解析为 list[dict]，每条包含至少 job_title + company
    """

    def __init__(self, config: SourceConfig):
        self.config = config
        self.raw_html: Optional[str] = None
        self.raw_records: list = []

    # ── 子类必须实现 ──

    @abstractmethod
    def fetch(self) -> str:
        """
        获取原始数据。

        返回:
            原始数据（HTML 字符串 / 文件路径 / 其他标识）
        """
        ...

    @abstractmethod
    def parse(self, raw_data: str) -> list:
        """
        解析原始数据为结构化记录列表。

        参数:
            raw_data: fetch() 的返回值

        返回:
            list[dict]，每条至少包含 job_title
        """
        ...

    # ── 可选覆写 ──

    def normalize(self, records: list) -> pd.DataFrame:
        """
        将解析结果标准化为统一字段的 DataFrame。

        参数:
            records: parse() 返回的记录列表

        返回:
            包含 STANDARD_COLUMNS 的 DataFrame
        """
        if not records:
            return create_empty_df()

        df = pd.DataFrame(records)

        # 补全缺失的标准字段
        for col in STANDARD_COLUMNS:
            if col not in df.columns:
                df[col] = ""

        # 填充来源信息
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        df["source_platform"] = df["source_platform"].replace("", self.config.source_name)
        df["source_type"] = df["source_type"].replace("", self.config.source_type)
        df["crawl_time"] = df["crawl_time"].replace("", now_str)

        # 确保字段顺序
        df = df[STANDARD_COLUMNS]
        return df

    def save_raw(self, df: pd.DataFrame) -> str:
        """
        保存原始采集数据。

        参数:
            df: 标准化后的 DataFrame

        返回:
            保存路径
        """
        path = self.config.output_raw_path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    def clean(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        对标准化数据进行清洗（可覆写）。

        默认行为：去除 job_title 为空的行，去重。
        """
        if df.empty:
            return df

        df = df.copy()

        # 去除标题为空的行
        df = df[df["job_title"].astype(str).str.strip().astype(bool)]

        # 按 job_title + company + city 去重
        df = df.drop_duplicates(subset=["job_title", "company", "city"], keep="first")

        # 重置索引
        df = df.reset_index(drop=True)
        return df

    def save_clean(self, df: pd.DataFrame) -> str:
        """
        保存清洗后的数据。

        参数:
            df: 清洗后的 DataFrame

        返回:
            保存路径
        """
        path = self.config.output_clean_path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    def run(self) -> pd.DataFrame:
        """
        执行完整采集流程：fetch → parse → normalize → save_raw → clean → save_clean。

        返回:
            清洗后的 DataFrame
        """
        print(f"[{self.config.source_name}] 开始采集...")

        # 1. 获取原始数据
        raw_data = self.fetch()
        if raw_data is None:
            print(f"[{self.config.source_name}] 未获取到数据，跳过")
            return create_empty_df()

        # 2. 解析
        records = self.parse(raw_data)
        print(f"[{self.config.source_name}] 解析到 {len(records)} 条记录")

        if not records:
            return create_empty_df()

        # 3. 标准化
        df = self.normalize(records)
        print(f"[{self.config.source_name}] 标准化完成，{len(df)} 条")

        # 4. 保存原始数据
        raw_path = self.save_raw(df)
        print(f"[{self.config.source_name}] 原始数据已保存: {raw_path}")

        # 5. 清洗
        df_clean = self.clean(df)
        print(f"[{self.config.source_name}] 清洗完成，{len(df_clean)} 条")

        # 6. 保存清洗数据
        clean_path = self.save_clean(df_clean)
        print(f"[{self.config.source_name}] 清洗数据已保存: {clean_path}")

        return df_clean
