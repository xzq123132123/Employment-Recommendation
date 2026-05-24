"""数据加载模块：读取 CSV 数据文件，支持多源合并"""

import os
import pandas as pd


def get_data_path(filename: str) -> str:
    """获取 data 目录下文件的绝对路径"""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, "data", filename)


# ── 多源清洗文件列表 ──────────────────────────────────────────
CLEAN_FILES = [
    "processed/jobs_clean.csv",
    "processed/company_jobs_clean.csv",
    "processed/university_jobs_clean.csv",
    "processed/state_owned_jobs_clean.csv",
    "processed/research_jobs_clean.csv",
    "processed/imported_jobs_clean.csv",
    "processed/all_sources_merged.csv",
]


def load_raw_data() -> pd.DataFrame:
    """
    加载岗位数据。

    优先级：
    1. 合并读取 data/processed/ 下所有清洗文件
    2. 若全部不存在，读取 data/sample_jobs.csv
    """
    # 尝试合并多个清洗文件
    dfs = []
    for rel_path in CLEAN_FILES:
        path = get_data_path(rel_path)
        if os.path.exists(path):
            try:
                df = pd.read_csv(path, encoding="utf-8")
                if not df.empty:
                    dfs.append(df)
            except Exception:
                try:
                    df = pd.read_csv(path, encoding="utf-8-sig")
                    if not df.empty:
                        dfs.append(df)
                except Exception:
                    pass

    if dfs:
        merged = pd.concat(dfs, ignore_index=True)
        # 按 job_title + company + city 去重
        if all(col in merged.columns for col in ["job_title", "company", "city"]):
            merged = merged.drop_duplicates(subset=["job_title", "company", "city"], keep="first")
        merged = merged.reset_index(drop=True)
        return merged

    # fallback: 读取示例数据
    path = get_data_path("sample_jobs.csv")
    if not os.path.exists(path):
        return pd.DataFrame()
    return pd.read_csv(path, encoding="utf-8")


def load_clean_data() -> pd.DataFrame:
    """加载清洗后的岗位数据（兼容旧接口）"""
    path = get_data_path("processed/jobs_clean.csv")
    if not os.path.exists(path):
        return pd.DataFrame()
    return pd.read_csv(path, encoding="utf-8")


def save_clean_data(df: pd.DataFrame) -> None:
    """保存清洗后的数据到 processed 目录"""
    path = get_data_path("processed/jobs_clean.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8")
