"""技能词典模块：定义分层技能词典，支持按类别分析"""

# ── 分层技能词典 ──────────────────────────────────────────
# 格式: { 类别: { 技能名: [别名列表] } }
SKILL_CATEGORIES = {
    "编程语言": {
        "Python": ["python"],
        "C++": ["c++", "cpp"],
        "Java": ["java"],
        "Go": ["golang", " go "],
        "SQL": ["sql"],
        "JavaScript": ["javascript", "js"],
        "TypeScript": ["typescript", "ts"],
        "Shell": ["shell", "bash"],
    },
    "深度学习框架": {
        "PyTorch": ["pytorch"],
        "TensorFlow": ["tensorflow", "tf"],
        "Transformers": ["transformers", "huggingface"],
        "Keras": ["keras"],
        "PaddlePaddle": ["paddlepaddle", "paddle"],
    },
    "大模型技术": {
        "LLM": ["llm", "大模型"],
        "RAG": ["rag"],
        "Agent": ["agent", "agents"],
        "LangChain": ["langchain"],
        "LlamaIndex": ["llamaindex"],
        "Prompt Engineering": ["prompt engineering", "prompt"],
        "LoRA": ["lora"],
        "SFT": ["sft"],
        "RLHF": ["rlhf"],
        "DPO": ["dpo"],
        "LLM微调": ["llm微调", "大模型微调", "微调"],
        "DeepSpeed": ["deepspeed"],
        "vLLM": ["vllm"],
        "Embedding": ["embedding", "向量化"],
        "ChatGLM": ["chatglm"],
        "Qwen": ["qwen", "通义千问"],
    },
    "多模态": {
        "CLIP": ["clip"],
        "VLM": ["vlm", "视觉语言模型"],
        "Diffusion": ["diffusion"],
        "Stable Diffusion": ["stable diffusion", "sd"],
        "GAN": ["gan"],
        "ComfyUI": ["comfyui"],
        "多模态": ["多模态"],
        "图文理解": ["图文理解"],
        "多模态对齐": ["多模态对齐"],
    },
    "计算机视觉": {
        "OpenCV": ["opencv"],
        "YOLO": ["yolo"],
        "OCR": ["ocr"],
        "目标检测": ["目标检测", "目标识别"],
        "图像分割": ["图像分割", "语义分割", "实例分割"],
        "图像处理": ["图像处理", "图像识别"],
        "工业视觉": ["工业视觉", "工业检测"],
        "SAM": ["sam", "segment anything"],
    },
    "NLP": {
        "NLP": ["nlp", "自然语言处理"],
        "文本分类": ["文本分类"],
        "信息抽取": ["信息抽取"],
        "知识图谱": ["知识图谱"],
        "命名实体识别": ["命名实体识别", "ner"],
        "文本生成": ["文本生成"],
        "机器翻译": ["机器翻译"],
    },
    "工程部署": {
        "Docker": ["docker"],
        "Kubernetes": ["kubernetes", "k8s"],
        "FastAPI": ["fastapi"],
        "Flask": ["flask"],
        "Django": ["django"],
        "TensorRT": ["tensorrt"],
        "CUDA": ["cuda"],
        "ONNX": ["onnx"],
        "模型部署": ["模型部署"],
        "推理优化": ["推理优化", "推理加速"],
        "模型量化": ["模型量化"],
        "MLflow": ["mlflow"],
        "CI/CD": ["ci/cd", "cicd"],
    },
    "数据库": {
        "MySQL": ["mysql"],
        "PostgreSQL": ["postgresql", "postgres"],
        "MongoDB": ["mongodb", "mongo"],
        "Redis": ["redis"],
        "Milvus": ["milvus"],
        "FAISS": ["faiss"],
        "Elasticsearch": ["elasticsearch", "es"],
        "Neo4j": ["neo4j"],
    },
    "数据分析": {
        "pandas": ["pandas"],
        "numpy": ["numpy"],
        "matplotlib": ["matplotlib"],
        "plotly": ["plotly"],
        "数据分析": ["数据分析"],
        "数据可视化": ["数据可视化", "可视化"],
        "Tableau": ["tableau"],
        "BI": ["bi", "商业智能"],
        "Excel": ["excel"],
        "Spark": ["spark"],
        "Flink": ["flink"],
        "Hadoop": ["hadoop"],
        "特征工程": ["特征工程"],
        "推荐系统": ["推荐系统"],
        "XGBoost": ["xgboost"],
        "A/B测试": ["a/b测试", "ab测试"],
    },
    "机械/自动化": {
        "AutoCAD": ["autocad"],
        "SolidWorks": ["solidworks"],
        "PLC": ["plc"],
        "机械设计": ["机械设计"],
        "有限元": ["有限元", "fea", "ansys"],
        "机器人": ["机器人", "robot"],
        "自动化控制": ["自动化控制", "自动控制"],
        "CATIA": ["catia"],
        "UG": ["ug", "nx"],
        "Pro/E": ["pro/e", "proe", "creo"],
        "运动控制": ["运动控制"],
        "嵌入式": ["嵌入式", "embedded"],
        "传感器": ["传感器"],
        "LabVIEW": ["labview"],
        "MATLAB": ["matlab"],
    },
    "材料/化工": {
        "SEM": ["sem", "扫描电镜"],
        "XRD": ["xrd", "x射线衍射"],
        "TEM": ["tem", "透射电镜"],
        "电化学": ["电化学"],
        "材料表征": ["材料表征", "材料检测"],
        "薄膜制备": ["薄膜制备", "镀膜"],
        "化学合成": ["化学合成", "合成化学"],
        "Origin": ["origin"],
        "XPS": ["xps"],
        "AFM": ["afm", "原子力显微镜"],
        "DFT": ["dft", "密度泛函"],
        "电池": ["电池", "锂电池", "储能"],
        "催化剂": ["催化剂", "催化"],
        "高分子": ["高分子", "polymer"],
    },
    "生物医药": {
        "PCR": ["pcr"],
        "细胞培养": ["细胞培养", "cell culture"],
        "ELISA": ["elisa"],
        "药物研发": ["药物研发", "drug discovery"],
        "临床试验": ["临床试验", "clinical trial"],
        "医学检验": ["医学检验"],
        "Western Blot": ["western blot", "wb"],
        "流式细胞术": ["流式细胞术", "flow cytometry"],
        "基因编辑": ["基因编辑", "crispr"],
        "蛋白质纯化": ["蛋白质纯化", "蛋白纯化"],
        "动物实验": ["动物实验"],
        "生物信息学": ["生物信息学", "bioinformatics"],
        "SPSS": ["spss"],
        "R语言": ["r语言", "r language"],
    },
    "电商运营": {
        "淘宝": ["淘宝", "taobao"],
        "京东": ["京东", "jd"],
        "抖音": ["抖音", "douyin", "tiktok"],
        "小红书": ["小红书"],
        "选品": ["选品"],
        "投放": ["投放", "信息流"],
        "直播运营": ["直播运营", "直播带货"],
        "SEO": ["seo"],
        "SEM营销": ["sem营销", "sem"],
        "用户增长": ["用户增长", "增长黑客"],
        "社群运营": ["社群运营"],
        "内容运营": ["内容运营"],
        "活动策划": ["活动策划"],
        "供应链": ["供应链"],
    },
    "金融财会": {
        "财务分析": ["财务分析"],
        "审计": ["审计"],
        "证券": ["证券"],
        "基金": ["基金"],
        "风控": ["风控", "风险控制"],
        "CPA": ["cpa"],
        "CFA": ["cfa"],
        "会计": ["会计", "accounting"],
        "税务": ["税务"],
        "资产评估": ["资产评估"],
        "量化分析": ["量化分析", "量化"],
        "金融建模": ["金融建模"],
        "Python金融": ["python金融"],
        "Wind": ["wind"],
    },
    "设计传媒": {
        "Photoshop": ["photoshop", "ps"],
        "Illustrator": ["illustrator", "ai设计"],
        "Figma": ["figma"],
        "视频剪辑": ["视频剪辑", "剪辑"],
        "Premiere": ["premiere", "pr"],
        "After Effects": ["after effects", "ae"],
        "UI设计": ["ui设计", "ui"],
        "UX设计": ["ux设计", "ux", "ue"],
        "平面设计": ["平面设计"],
        "三维建模": ["三维建模", "3d建模"],
        "C4D": ["c4d", "cinema 4d"],
        "Blender": ["blender"],
        "Sketch": ["sketch"],
        "品牌设计": ["品牌设计"],
    },
    "销售市场": {
        "客户开发": ["客户开发", "拓客"],
        "商务谈判": ["商务谈判"],
        "市场推广": ["市场推广", "推广"],
        "渠道销售": ["渠道销售", "渠道"],
        "CRM": ["crm"],
        "B2B销售": ["b2b销售", "b2b"],
        "大客户销售": ["大客户销售"],
        "市场调研": ["市场调研"],
        "品牌策划": ["品牌策划"],
        "活动执行": ["活动执行"],
        "电话销售": ["电话销售", "电销"],
        "区域经理": ["区域经理"],
    },
    "其他": {
        "机器学习": ["机器学习", "machine learning", "ml"],
        "深度学习": ["深度学习", "deep learning", "dl"],
        "Spring Boot": ["spring boot", "springboot"],
        "React": ["react"],
        "Vue": ["vue"],
        "ROS": ["ros"],
        "AWS": ["aws"],
        "需求分析": ["需求分析"],
        "产品设计": ["产品设计", "产品规划"],
        "项目管理": ["项目管理"],
        "用户研究": ["用户研究"],
    },
}

# ── 兼容旧接口的扁平词典 ──────────────────────────────────
# 从分层词典自动生成，供 skill_extractor.py 使用
SKILL_DICTIONARY = {}
for _cat, _skills in SKILL_CATEGORIES.items():
    SKILL_DICTIONARY.update(_skills)

# ── 技能→类别反向映射 ──────────────────────────────────────
SKILL_TO_CATEGORY = {}
for _cat, _skills in SKILL_CATEGORIES.items():
    for _skill_name in _skills:
        SKILL_TO_CATEGORY[_skill_name] = _cat


def get_all_skills() -> list:
    """返回所有技能关键词（用于匹配的别名列表）"""
    all_keywords = []
    for keywords in SKILL_DICTIONARY.values():
        all_keywords.extend(keywords)
    return all_keywords


def get_skill_names() -> list:
    """返回所有标准技能名称"""
    return list(SKILL_DICTIONARY.keys())


def get_skill_category(skill_name: str) -> str:
    """返回技能所属类别，未知技能归入'其他'"""
    return SKILL_TO_CATEGORY.get(skill_name, "其他")


def get_categories() -> list:
    """返回所有技能类别名称"""
    return list(SKILL_CATEGORIES.keys())
