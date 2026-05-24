"""行业分类模块：支持多行业大类分类"""

import pandas as pd

# 行业大类映射
INDUSTRY_CATEGORIES = {
    "AI/互联网": ["人工智能", "互联网", "金融科技", "云计算", "智能制造", "数据服务", "芯片", "游戏", "医疗健康", "教育", "农业科技", "电商"],
    "机械/自动化": ["机械", "汽车", "航空", "航天", "自动化", "机器人", "装备制造", "重工", "仪器仪表"],
    "材料/化工": ["材料", "化工", "新能源", "电池", "半导体材料", "涂料", "塑料", "橡胶", "钢铁"],
    "生物医药": ["医药", "生物", "医疗", "制药", "CRO", "基因", "诊断", "医疗器械"],
    "电商运营": ["电商", "零售", "跨境", "直播", "团购", "新零售"],
    "金融财会": ["金融", "银行", "保险", "证券", "基金", "信托", "会计", "审计"],
    "设计传媒": ["设计", "传媒", "广告", "影视", "动画", "游戏美术", "品牌"],
    "销售市场": ["销售", "市场", "营销", "商务", "渠道", "品牌推广"],
}


def classify_industry(industry: str) -> str:
    """根据公司行业判断行业大类"""
    if not isinstance(industry, str):
        return "其他"

    for category, keywords in INDUSTRY_CATEGORIES.items():
        for kw in keywords:
            if kw in industry:
                return category

    return "其他"


def add_industry_category(df: pd.DataFrame) -> pd.DataFrame:
    """补全行业大类字段"""
    if "industry_category" not in df.columns:
        df["industry_category"] = df["industry"].apply(classify_industry)
    else:
        mask = df["industry_category"].isna() | (df["industry_category"] == "")
        df.loc[mask, "industry_category"] = df.loc[mask, "industry"].apply(classify_industry)
    return df
