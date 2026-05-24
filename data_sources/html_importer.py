"""HTML 导入器：解析本地 HTML 文件中的招聘信息"""

import os
import re
import pandas as pd
from typing import Optional
from .base_source import BaseSource, STANDARD_COLUMNS
from .source_config import SourceConfig, HTML_IMPORT_CONFIG


class HtmlImporter(BaseSource):
    """
    本地 HTML 文件导入器。

    支持解析以下类型的 HTML 页面：
    1. 企业官网招聘列表页（table / div 列表）
    2. 高校就业信息网公告页
    3. 招聘公告详情页

    子类可覆写 parse() 以适配特定网站结构。
    """

    def __init__(self, config: SourceConfig = None, html_path: str = ""):
        config = config or HTML_IMPORT_CONFIG
        if html_path:
            config.local_html_path = html_path
        config.use_local_html = True
        super().__init__(config)

    def fetch(self) -> Optional[str]:
        """读取本地 HTML 文件"""
        path = self.config.local_html_path
        if not os.path.exists(path):
            print(f"[{self.config.source_name}] 文件不存在: {path}")
            return None

        with open(path, encoding=self.config.encoding, errors="ignore") as f:
            html = f.read()

        print(f"[{self.config.source_name}] 已读取 HTML: {path} ({len(html)} 字符)")
        return html

    def parse(self, raw_data: str) -> list:
        """
        解析 HTML 提取招聘信息。

        尝试三种常见结构：
        1. table 行（tr/td）
        2. div 列表（class 含 job/item/card/list）
        3. 通用文本提取
        """
        if not raw_data:
            return []

        records = []

        # 策略 1: 解析 table 表格
        records = self._parse_table(raw_data)
        if records:
            return records

        # 策略 2: 解析 div 列表
        records = self._parse_div_list(raw_data)
        if records:
            return records

        # 策略 3: 通用正则提取
        records = self._parse_generic(raw_data)
        return records

    def _parse_table(self, html: str) -> list:
        """从 table 标签中提取岗位信息"""
        records = []

        # 提取所有 tr
        tr_pattern = re.compile(r"<tr[^>]*>(.*?)</tr>", re.DOTALL | re.IGNORECASE)
        td_pattern = re.compile(r"<td[^>]*>(.*?)</td>", re.DOTALL | re.IGNORECASE)
        tag_strip = re.compile(r"<[^>]+>")

        rows = tr_pattern.findall(html)
        for row_html in rows:
            cells = td_pattern.findall(row_html)
            if len(cells) < 2:
                continue

            # 清理 HTML 标签
            clean_cells = [tag_strip.sub("", c).strip() for c in cells]

            # 跳过表头行
            if any(h in "".join(clean_cells) for h in ["岗位", "职位", "公司", "招聘"]):
                if any(h in clean_cells[0] for h in ["岗位", "职位"]):
                    continue

            # 智能映射：根据列数和内容猜测字段
            record = self._guess_fields(clean_cells)
            if record and record.get("job_title"):
                records.append(record)

        return records

    def _parse_div_list(self, html: str) -> list:
        """从 div 列表中提取岗位信息"""
        records = []

        # 查找常见的岗位列表容器
        job_patterns = [
            re.compile(r'class="[^"]*(?:job|position|vacancy|recruit)[^"]*"[^>]*>(.*?)</div>',
                        re.DOTALL | re.IGNORECASE),
        ]

        tag_strip = re.compile(r"<[^>]+>")

        for pattern in job_patterns:
            matches = pattern.findall(html)
            for match in matches:
                text = tag_strip.sub(" ", match).strip()
                text = re.sub(r"\s+", " ", text)
                if len(text) > 5:
                    record = self._extract_from_text(text)
                    if record and record.get("job_title"):
                        records.append(record)

        return records

    def _parse_generic(self, html: str) -> list:
        """通用文本提取：从整个 HTML 中提取包含关键词的段落"""
        records = []
        tag_strip = re.compile(r"<[^>]+>")

        # 提取所有文本段落
        text = tag_strip.sub("\n", html)
        text = re.sub(r"\n\s*\n", "\n", text)

        # 查找包含薪资、学历等关键词的行
        job_keywords = ["工程师", "分析师", "设计师", "经理", "专员", "研究员",
                         "开发", "算法", "运维", "测试", "产品", "运营",
                         "K", "月薪", "薪资", "学历", "经验"]

        for line in text.split("\n"):
            line = line.strip()
            if len(line) < 8:
                continue
            if any(kw in line for kw in job_keywords):
                record = self._extract_from_text(line)
                if record and record.get("job_title"):
                    records.append(record)

        return records

    def _guess_fields(self, cells: list) -> dict:
        """根据单元格内容猜测字段映射"""
        record = {}
        if len(cells) >= 1:
            record["job_title"] = cells[0]
        if len(cells) >= 2:
            # 判断第二个字段是公司还是城市
            v = cells[1]
            city_keywords = ["北京", "上海", "广州", "深圳", "杭州", "成都",
                             "武汉", "南京", "西安", "苏州", "长沙", "重庆",
                             "天津", "郑州", "合肥", "厦门", "青岛", "大连"]
            if any(c in v for c in city_keywords):
                record["city"] = v
                if len(cells) >= 3:
                    record["company"] = cells[2]
            else:
                record["company"] = v
        if len(cells) >= 4:
            for c in cells[3:]:
                if re.search(r"\d+[kK万千]", c):
                    record["salary"] = c
                elif any(e in c for e in ["本科", "硕士", "博士", "大专"]):
                    record["education"] = c
                elif any(e in c for e in ["经验", "年", "应届"]):
                    record["experience"] = c

        record["source_platform"] = "html_import"
        record["source_type"] = "html_import"
        return record

    def _extract_from_text(self, text: str) -> dict:
        """从纯文本中提取岗位信息"""
        record = {}

        # 尝试提取岗位名称（取第一个有意义的短语）
        title_match = re.search(r"([一-龥]{2,20}(?:工程师|分析师|设计师|经理|专员|研究员|"
                                 r"开发|算法|运维|测试|产品|运营|主管|总监|教授|医生))", text)
        if title_match:
            record["job_title"] = title_match.group(1)

        # 提取薪资
        salary_match = re.search(r"(\d+[\-~]\d+\s*[kK万千元](?:·\d+薪)?)", text)
        if salary_match:
            record["salary"] = salary_match.group(1)

        # 提取城市
        city_match = re.search(r"(北京|上海|广州|深圳|杭州|成都|武汉|南京|西安|苏州|长沙|重庆)", text)
        if city_match:
            record["city"] = city_match.group(1)

        # 提取学历
        edu_match = re.search(r"(博士|硕士|本科|大专|不限)", text)
        if edu_match:
            record["education"] = edu_match.group(1)

        record["source_platform"] = "html_import"
        record["source_type"] = "html_import"
        return record


def import_html_file(html_path: str, encoding: str = "utf-8") -> pd.DataFrame:
    """
    便捷函数：导入单个 HTML 文件。

    参数:
        html_path: HTML 文件路径
        encoding: 文件编码

    返回:
        清洗后的 DataFrame
    """
    config = SourceConfig(
        source_name="imported_jobs",
        source_type="html_import",
        use_local_html=True,
        local_html_path=html_path,
        encoding=encoding,
    )
    importer = HtmlImporter(config=config)
    return importer.run()
