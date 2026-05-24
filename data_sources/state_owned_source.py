"""
国聘/央企招聘公告解析器（预留）。

接入指南：
    1. 继承 BaseSource
    2. 实现 fetch()：获取国聘或央企招聘页面
    3. 实现 parse()：解析招聘公告中的岗位信息

示例目标网站：
    - 国聘网: https://www.iguopin.com/
    - 国务院国资委-央企招聘: http://www.sasac.gov.cn/
    - 中国人才热线: http://www.cjol.com/
    - 各央企官方招聘页

常见页面结构：
    - 岗位列表页：分页列表，包含岗位名、公司、地点、发布时间
    - 公告详情页：包含完整的岗位描述、任职要求、薪资范围

注意事项：
    - 国聘/央企网站通常公开访问
    - 部分央企使用独立的招聘系统
    - 公告类岗位更新频率较低（季度/年度招聘）
    - 数据字段可能不够结构化，需要从自然文本中提取
"""

import pandas as pd
from typing import Optional
from .base_source import BaseSource, create_empty_df
from .source_config import SourceConfig, STATE_OWNED_CONFIG


class StateOwnedSource(BaseSource):
    """
    国聘/央企招聘公告解析器。

    当前为预留模板，接入具体数据源时需覆写 fetch() 和 parse()。
    """

    def __init__(self, config: SourceConfig = None):
        config = config or STATE_OWNED_CONFIG
        super().__init__(config)

    def fetch(self) -> Optional[str]:
        """
        获取国聘/央企招聘页面。

        实际接入时：
            import requests
            resp = requests.get(self.config.start_url,
                                headers=self.config.headers,
                                timeout=self.config.timeout)
            resp.encoding = self.config.encoding
            return resp.text
        """
        if self.config.use_local_html and self.config.local_html_path:
            import os
            if os.path.exists(self.config.local_html_path):
                with open(self.config.local_html_path, encoding=self.config.encoding) as f:
                    return f.read()

        if not self.config.start_url:
            print(f"[{self.config.source_name}] 未配置 start_url，跳过")
            return None

        # TODO: 实际 HTTP 请求
        print(f"[{self.config.source_name}] 预留模块，需配置 start_url 后实现 fetch()")
        return None

    def parse(self, raw_data: str) -> list:
        """
        解析国聘/央企招聘页面。

        实现建议：
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(raw_data, "html.parser")
            # 提取岗位列表
            items = soup.select(".job-item") 或 soup.select("table tr")
            for item in items:
                record = {
                    "job_title": ...,
                    "company": ...,
                    "city": ...,
                    ...
                }
                records.append(record)
        """
        if not raw_data:
            return []

        # TODO: 根据目标网站实现解析逻辑
        return []
