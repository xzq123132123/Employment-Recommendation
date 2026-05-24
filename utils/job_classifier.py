"""岗位方向分类模块：根据岗位名和技能自动判断岗位方向"""

import pandas as pd

# 岗位方向分类规则
DIRECTION_RULES = [
    # ── AI/互联网 ──
    ("大模型", ["llm", "大模型", "rag", "agent", "微调", "lora", "sft", "rlhf", "dpo", "deepspeed", "提示工程", "prompt"]),
    ("计算机视觉", ["opencv", "yolo", "图像", "视觉", "检测", "分割", "ocr", "cv", "目标检测", "点云", "3d检测"]),
    ("自然语言处理", ["nlp", "文本", "知识图谱", "信息抽取", "命名实体", "对话系统", "文本分类", "文本生成", "内容安全"]),
    ("多模态", ["多模态", "clip", "vlm", "图文", "diffusion", "stable diffusion", "图像生成", "视频理解", "数字人", "语音", "tts", "asr", "comfyui", "gan"]),
    ("AI工程化", ["docker", "k8s", "部署", "推理加速", "vllm", "tensorrt", "mlops", "模型部署", "推理优化", "ci/cd", "sre", "devops", "芯片", "编译器", "边缘计算", "嵌入式ai"]),
    ("AI产品", ["ai产品", "产品经理", "需求分析", "原型", "解决方案", "运营", "项目管理", "售前", "合规", "伦理", "标注"]),
    ("数据分析", ["sql", "数据分析", "bi", "可视化", "数据仓库", "数据治理", "数据挖掘", "大数据", "etl", "数仓"]),
    ("后端开发", ["后端", "java", "spring", "django", "flask", "fastapi", "全栈", "前端", "web开发"]),
    ("算法工程", ["机器学习", "深度学习", "推荐算法", "搜索算法", "量化", "联邦学习", "强化学习", "数据科学", "风控"]),
    # ── 机械/自动化 ──
    ("机械设计", ["机械设计", "结构设计", "solidworks", "catia", "pro/e", "creo", "ug"]),
    ("自动化控制", ["plc", "自动化", "运动控制", "伺服", "变频器", "labview"]),
    ("仿真分析", ["有限元", "ansys", "仿真", "cae", "疲劳分析", "热分析"]),
    ("机器人", ["机器人", "robot", "ros", "工业机器人", "协作机器人"]),
    # ── 材料/化工 ──
    ("材料研发", ["材料研发", "新材料", "高分子", "复合材料", "金属材料"]),
    ("材料检测", ["sem", "xrd", "tem", "xps", "afm", "材料表征", "检测分析"]),
    ("化学研发", ["化学合成", "有机合成", "催化剂", "电化学", "工艺开发"]),
    ("新能源材料", ["电池", "锂电池", "储能", "光伏", "新能源"]),
    # ── 生物医药 ──
    ("生物研发", ["基因", "蛋白", "细胞", "分子克隆", "crispr", "western blot"]),
    ("药物研发", ["药物", "药理", "药代", "临床前", "adme"]),
    ("临床试验", ["临床试验", "临床监查", "gcp", "cra", "crc"]),
    ("医学检验", ["检验", "病理", "免疫", "生化", "微生物"]),
    # ── 电商运营 ──
    ("电商运营", ["淘宝", "天猫", "京东", "拼多多", "店铺运营", "选品"]),
    ("直播运营", ["直播", "短视频", "抖音", "快手", "带货"]),
    ("用户增长", ["增长", "拉新", "留存", "转化", "漏斗"]),
    ("内容运营", ["内容", "文案", "种草", "小红书", "内容营销"]),
    # ── 金融财会 ──
    ("财务会计", ["财务", "会计", "审计", "税务", "报表", "cpa"]),
    ("投资分析", ["投资", "证券", "基金", "研报", "估值", "cfa"]),
    ("风控合规", ["风控", "合规", "反洗钱", "信用评估", "内控"]),
    # ── 设计传媒 ──
    ("UI/UX设计", ["ui", "ux", "ue", "交互设计", "用户体验", "figma"]),
    ("视觉设计", ["平面设计", "品牌设计", "vi", "logo", "排版"]),
    ("视频制作", ["视频", "剪辑", "pr", "ae", "后期", "特效"]),
    # ── 销售市场 ──
    ("销售", ["销售", "客户", "商务", "b2b", "大客户", "渠道"]),
    ("市场推广", ["市场", "推广", "品牌", "营销", "活动策划"]),
]


def classify_job_direction(title: str, skills: str) -> str:
    """
    根据岗位名和技能判断岗位方向。

    参数:
        title: 岗位名称
        skills: 技能要求

    返回:
        岗位方向字符串
    """
    combined = f"{title} {skills}".lower() if isinstance(skills, str) else title.lower()

    for direction, keywords in DIRECTION_RULES:
        for kw in keywords:
            if kw in combined:
                return direction

    return "其他"


def add_job_direction(df: pd.DataFrame) -> pd.DataFrame:
    """补全岗位方向字段"""
    if "job_direction" not in df.columns:
        df["job_direction"] = df.apply(
            lambda row: classify_job_direction(
                str(row.get("job_title", "")),
                str(row.get("skills", ""))
            ), axis=1
        )
    else:
        mask = df["job_direction"].isna() | (df["job_direction"] == "")
        df.loc[mask, "job_direction"] = df.loc[mask].apply(
            lambda row: classify_job_direction(
                str(row.get("job_title", "")),
                str(row.get("skills", ""))
            ), axis=1
        )
    return df
