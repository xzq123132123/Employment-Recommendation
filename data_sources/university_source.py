"""
高校就业信息网解析器（预留）。

接入指南：
    1. 继承 BaseSource
    2. 实现 fetch()：获取就业信息网列表页 HTML
    3. 实现 parse()：解析公告列表中的岗位信息

示例目标网站：
    - 清华大学就业信息网: https://career.tsinghua.edu.cn/
    - 北京大学就业指导中心: https://scc.pku.edu.cn/
    - 浙江大学就业指导与服务中心: https://www.career.zju.edu.cn/
    - 各高校就业信息网（通常为类似结构）

常见页面结构：
    - 公告列表页：table 或 div 列表，包含标题、时间、链接
    - 详情页：包含完整的岗位描述、要求、联系方式

注意事项：
    - 高校就业网通常公开访问，无需登录
    - 部分学校需要校内 VPN，无法外部访问
    - 页面结构各校不同，需逐校适配
    - 公告类信息时效性强，建议定期采集
"""

import pandas as pd
from typing import Optional
from .base_source import BaseSource, create_empty_df
from .source_config import SourceConfig, UNIVERSITY_CONFIG


class UniversitySource(BaseSource):
    """
    高校就业信息网解析器。

    当前为预留模板，接入具体高校时需覆写 fetch() 和 parse()。
    """

    def __init__(self, config: SourceConfig = None):
        config = config or UNIVERSITY_CONFIG
        super().__init__(config)

    def fetch(self) -> Optional[str]:
        """
        获取高校就业信息网页面。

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
        解析高校就业信息网页面。

        常见结构：
        1. 公告列表页：提取公告标题、发布日期、详情链接
        2. 详情页：提取岗位名称、公司、要求等

        实现建议：
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(raw_data, "html.parser")
            rows = soup.select("table tr") 或 soup.select(".job-item")
            ...
        """
        if not raw_data:
            return []

        # TODO: 根据目标高校就业网实现解析逻辑
        return []
