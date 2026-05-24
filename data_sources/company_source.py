"""
企业官网招聘页解析器（预留）。

接入指南：
    1. 继承 BaseSource
    2. 实现 fetch()：发送 HTTP 请求获取招聘页 HTML
    3. 实现 parse()：根据目标网站的 DOM 结构提取岗位信息
    4. 在 source_config.py 中配置 start_url 并设置 enabled=True

示例目标网站：
    - 华为招聘: https://career.huawei.com/reccampportal/
    - 腾讯招聘: https://careers.tencent.com/
    - 阿里招聘: https://talent.alibaba.com/
    - 字节跳动: https://jobs.bytedance.com/

注意事项：
    - 仅采集公开页面，不模拟登录
    - 遵守 robots.txt 规则
    - 设置合理的 request_interval（建议 >= 3 秒）
    - 部分网站使用 JS 渲染，需要额外处理（本框架暂不支持）
"""

import pandas as pd
from typing import Optional
from .base_source import BaseSource, create_empty_df
from .source_config import SourceConfig, COMPANY_CONFIG


class CompanySource(BaseSource):
    """
    企业官网招聘页解析器。

    当前为预留模板，接入具体企业时需覆写 fetch() 和 parse()。
    """

    def __init__(self, config: SourceConfig = None):
        config = config or COMPANY_CONFIG
        super().__init__(config)

    def fetch(self) -> Optional[str]:
        """
        获取企业招聘页 HTML。

        实际接入时，使用 requests 库发送 GET 请求：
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
        # import requests
        # resp = requests.get(self.config.start_url, headers=self.config.headers, timeout=self.config.timeout)
        # resp.encoding = self.config.encoding
        # return resp.text
        print(f"[{self.config.source_name}] 预留模块，需配置 start_url 后实现 fetch()")
        return None

    def parse(self, raw_data: str) -> list:
        """
        解析企业招聘页 HTML。

        实际接入时，根据目标网站的 HTML 结构编写解析逻辑。
        常见模式：
            - BeautifulSoup 解析 table / div 列表
            - 正则匹配 JSON 数据（部分网站将数据嵌入 script 标签）
        """
        if not raw_data:
            return []

        # TODO: 根据目标网站实现解析逻辑
        # from bs4 import BeautifulSoup
        # soup = BeautifulSoup(raw_data, "html.parser")
        # ... 提取岗位信息 ...
        return []
