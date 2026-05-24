"""
科研院所/高校/医院招聘公告解析器（预留）。

接入指南：
    1. 继承 BaseSource
    2. 实现 fetch()：获取科研院所招聘公告页面
    3. 实现 parse()：解析招聘公告中的岗位信息

示例目标网站：
    - 中国科学院招聘: http://www.cas.cn/rc/
    - 中国医学科学院招聘: http://www.imicams.ac.cn/
    - 各省市人才引进公告
    - 高校人事处招聘公告
    - 医院招聘公告

常见页面结构：
    - 公告正文页：长文本，包含招聘岗位、条件、待遇、报名方式
    - 附件列表：PDF/Word 格式的岗位需求表

注意事项：
    - 科研院所招聘通常为公告形式，非结构化数据
    - 需要从自然文本中提取岗位名称、学历要求等
    - 部分公告仅提供邮箱报名，无在线链接
    - 公告时效性较长（半年至一年）
    - 可能包含多个岗位的合并公告
"""

import pandas as pd
from typing import Optional
from .base_source import BaseSource, create_empty_df
from .source_config import SourceConfig, RESEARCH_CONFIG


class ResearchNoticeSource(BaseSource):
    """
    科研院所/高校/医院招聘公告解析器。

    当前为预留模板，接入具体数据源时需覆写 fetch() 和 parse()。
    """

    def __init__(self, config: SourceConfig = None):
        config = config or RESEARCH_CONFIG
        super().__init__(config)

    def fetch(self) -> Optional[str]:
        """
        获取科研院所招聘公告页面。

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
        解析科研院所招聘公告。

        科研院所公告通常是长文本，需要从中提取：
        1. 岗位名称（通常以"一、招聘岗位"等标题引导）
        2. 招聘条件（学历、年龄、专业等）
        3. 薪资待遇
        4. 联系方式（仅用于标注来源，不采集个人信息）

        实现建议：
            import re
            # 按"一、二、三"或"1.2.3."分段
            sections = re.split(r'[一二三四五六七八九十]+[、.]', raw_data)
            for section in sections:
                # 提取岗位名称
                title_match = re.search(r'岗位[：:] *(.+)', section)
                ...
        """
        if not raw_data:
            return []

        # TODO: 根据目标网站实现解析逻辑
        return []
