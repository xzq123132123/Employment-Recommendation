"""
数据采集运行入口。

用法：
    # 运行所有已启用的数据源
    python -m data_sources.run_sources

    # 运行指定数据源
    python -m data_sources.run_sources --source csv_import
    python -m data_sources.run_sources --source html_import --path data/import/raw.html

    # 仅列出数据源状态
    python -m data_sources.run_sources --list
"""

import os
import sys
import argparse
import pandas as pd
from datetime import datetime

# 确保项目根目录在 path 中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data_sources.source_config import (
    get_all_configs, get_enabled_configs, PROCESSED_DIR,
    COMPANY_CONFIG, UNIVERSITY_CONFIG, STATE_OWNED_CONFIG,
    RESEARCH_CONFIG, HTML_IMPORT_CONFIG, CSV_IMPORT_CONFIG,
)
from data_sources.company_source import CompanySource
from data_sources.university_source import UniversitySource
from data_sources.state_owned_source import StateOwnedSource
from data_sources.research_notice_source import ResearchNoticeSource
from data_sources.html_importer import HtmlImporter
from data_sources.csv_importer import CsvImporter


# ── 数据源注册表 ──────────────────────────────────────────────
SOURCE_REGISTRY = {
    "company": (CompanySource, COMPANY_CONFIG),
    "university": (UniversitySource, UNIVERSITY_CONFIG),
    "state_owned": (StateOwnedSource, STATE_OWNED_CONFIG),
    "research": (ResearchNoticeSource, RESEARCH_CONFIG),
    "html_import": (HtmlImporter, HTML_IMPORT_CONFIG),
    "csv_import": (CsvImporter, CSV_IMPORT_CONFIG),
}


def list_sources():
    """列出所有数据源及其状态"""
    print("\n数据源状态:")
    print("-" * 60)
    for name, (cls, config) in SOURCE_REGISTRY.items():
        status = "已启用" if config.enabled else "未启用"
        print(f"  {name:20s} | {status:6s} | {config.source_name}")
    print("-" * 60)


def run_source(source_name: str, **kwargs) -> pd.DataFrame:
    """
    运行指定数据源。

    参数:
        source_name: 数据源名称（company / university / state_owned / research / html_import / csv_import）
        **kwargs: 传给数据源构造函数的额外参数（如 csv_path, html_path）

    返回:
        采集结果 DataFrame
    """
    if source_name not in SOURCE_REGISTRY:
        print(f"未知数据源: {source_name}")
        print(f"可用数据源: {', '.join(SOURCE_REGISTRY.keys())}")
        return pd.DataFrame()

    cls, config = SOURCE_REGISTRY[source_name]

    # 允许通过 kwargs 覆盖配置
    if "csv_path" in kwargs:
        config.local_csv_path = kwargs["csv_path"]
        config.enabled = True
    if "html_path" in kwargs:
        config.local_html_path = kwargs["html_path"]
        config.enabled = True
    if "url" in kwargs:
        config.start_url = kwargs["url"]
        config.enabled = True

    source = cls(config=config)
    return source.run()


def run_all_enabled() -> pd.DataFrame:
    """
    运行所有已启用的数据源，合并结果。

    返回:
        合并后的 DataFrame
    """
    enabled = get_enabled_configs()
    if not enabled:
        print("没有已启用的数据源")
        return pd.DataFrame()

    results = []
    for config in enabled:
        source_name = config.source_type
        if source_name in SOURCE_REGISTRY:
            cls, _ = SOURCE_REGISTRY[source_name]
            source = cls(config=config)
            df = source.run()
            if not df.empty:
                results.append(df)

    if not results:
        print("所有数据源均无数据")
        return pd.DataFrame()

    merged = pd.concat(results, ignore_index=True)
    print(f"\n合并结果: {len(merged)} 条记录")

    # 保存合并后的数据
    os.makedirs(PROCESSED_DIR, exist_ok=True)
    merged_path = os.path.join(PROCESSED_DIR, "all_sources_merged.csv")
    merged.to_csv(merged_path, index=False, encoding="utf-8-sig")
    print(f"合并数据已保存: {merged_path}")

    return merged


def main():
    parser = argparse.ArgumentParser(description="多源招聘数据采集工具")
    parser.add_argument("--source", "-s", type=str, help="指定数据源名称")
    parser.add_argument("--list", "-l", action="store_true", help="列出所有数据源")
    parser.add_argument("--all", "-a", action="store_true", help="运行所有已启用的数据源")
    parser.add_argument("--path", "-p", type=str, help="指定本地文件路径")
    parser.add_argument("--url", "-u", type=str, help="指定采集 URL")

    args = parser.parse_args()

    if args.list:
        list_sources()
        return

    if args.all:
        run_all_enabled()
        return

    if args.source:
        kwargs = {}
        if args.path:
            kwargs["csv_path"] = args.path
            kwargs["html_path"] = args.path
        if args.url:
            kwargs["url"] = args.url
        run_source(args.source, **kwargs)
        return

    # 默认：列出状态
    list_sources()
    print("\n用法示例:")
    print("  python -m data_sources.run_sources --all")
    print("  python -m data_sources.run_sources --source csv_import --path data/import/raw.csv")
    print("  python -m data_sources.run_sources --source html_import --path data/import/raw.html")


if __name__ == "__main__":
    main()
