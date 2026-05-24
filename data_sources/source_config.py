"""数据源配置模块：定义各数据源的采集参数"""

import os
from dataclasses import dataclass, field
from typing import Optional

# 项目根目录
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
PROCESSED_DIR = os.path.join(DATA_DIR, "processed")


@dataclass
class SourceConfig:
    """单个数据源的配置"""

    # 基本信息
    source_name: str = "unnamed"
    source_type: str = "unknown"  # company / university / state_owned / research / html_import / csv_import

    # 采集参数
    start_url: str = ""
    use_local_html: bool = False
    local_html_path: str = ""
    local_csv_path: str = ""

    # 输出路径
    output_raw_path: str = ""
    output_clean_path: str = ""

    # 控制参数
    enabled: bool = True
    request_interval: float = 2.0  # 请求间隔（秒）
    max_pages: int = 5
    timeout: int = 15
    encoding: str = "utf-8"

    # HTTP 请求头
    headers: dict = field(default_factory=lambda: {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    })

    def __post_init__(self):
        """自动补全输出路径"""
        if not self.output_raw_path:
            self.output_raw_path = os.path.join(PROCESSED_DIR, f"{self.source_name}_raw.csv")
        if not self.output_clean_path:
            self.output_clean_path = os.path.join(PROCESSED_DIR, f"{self.source_name}_clean.csv")


# ── 预置数据源配置 ──────────────────────────────────────────

COMPANY_CONFIG = SourceConfig(
    source_name="company_jobs",
    source_type="company",
    start_url="",
    enabled=False,  # 需要配置具体 URL 后启用
    request_interval=3.0,
    max_pages=10,
)

UNIVERSITY_CONFIG = SourceConfig(
    source_name="university_jobs",
    source_type="university",
    start_url="",
    enabled=False,
    request_interval=3.0,
    max_pages=5,
)

STATE_OWNED_CONFIG = SourceConfig(
    source_name="state_owned_jobs",
    source_type="state_owned",
    start_url="",
    enabled=False,
    request_interval=3.0,
    max_pages=5,
)

RESEARCH_CONFIG = SourceConfig(
    source_name="research_jobs",
    source_type="research",
    start_url="",
    enabled=False,
    request_interval=3.0,
    max_pages=5,
)

HTML_IMPORT_CONFIG = SourceConfig(
    source_name="imported_jobs",
    source_type="html_import",
    use_local_html=True,
    local_html_path=os.path.join(DATA_DIR, "import", "raw.html"),
    enabled=False,
)

CSV_IMPORT_CONFIG = SourceConfig(
    source_name="imported_jobs",
    source_type="csv_import",
    local_csv_path=os.path.join(DATA_DIR, "import", "raw.csv"),
    enabled=False,
)


def get_all_configs() -> list:
    """返回所有预置配置"""
    return [
        COMPANY_CONFIG,
        UNIVERSITY_CONFIG,
        STATE_OWNED_CONFIG,
        RESEARCH_CONFIG,
        HTML_IMPORT_CONFIG,
        CSV_IMPORT_CONFIG,
    ]


def get_enabled_configs() -> list:
    """返回所有已启用的配置"""
    return [c for c in get_all_configs() if c.enabled]
