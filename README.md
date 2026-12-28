# 🧭 Career Compass 2.0

> 基于 **Streamlit + Neon PostgreSQL (pgvector) + 智谱 GLM** 的垂类职业规划与求职辅导智能体（ReAct Agent + Self-RAG + HITL）。

🔗 **在线体验**：[employment-recommendation-demo.streamlit.app](https://employment-recommendation-demo.streamlit.app/)

---

## ✨ 核心能力

- **🤖 自主规划智能体（ReAct + 17 工具 + 动态交付物画布）**：一句话驱动改画像、测算/对比岗位、全库搜课、制定与重排周计划、JD 缺口诊断、1v1 模拟面试评分、随堂小测、STAR 简历改写与 Word/PDF 导出；支持 **📎 上传文件/截图（多模态视觉识别）** 与 **⏹️ 即时中止推理**。
- **🗂️ 个人求职知识库（Neon pgvector + Self-RAG）**：支持上传 PDF / Word（含 WPS 文本框）/ MD / TXT 或在线修改正文，自动调用 `GLM-Embedding-3` 向量化并执行「查询改写 + 向量/BM25 RRF 混合检索 + 低分二次扩检 + `[来源：文档 #片段]` 溯源引用与诚实拒答」。
- **🤝 人机协同审批闭环（HITL）**：简历提取技能同步画像、STAR 改写回写知识库、面试薄弱项生成冲刺计划、目标放弃等写操作均需人工点击批准后落库，确保可控安全。
- **🎯 双模式规划与全学科知识库**：内置 **325 个精选就业方向**、**1,026 个本硕专业目录**、**1,639 个国家职业分类** 与 **1,725 门分阶段课程（181 门完整学习包）**；个人画像选定「🎯 期望岗位」直达学习路线规划，未选则进入四维匹配推荐。
- **📊 自动化评测与观测看板**：内置 **40 项端到端自动化评测集**（工具编排 / Self-RAG / HITL / 安全红线 / 目标解析，40/40 通过）与管理员线上观测看板；游客可浏览全部基础页面，AI 对话与个人知识库仅对登录账号开放。

---

## 📸 界面预览

<p align="center">
  <img src="docs/screenshots/login.png" alt="登录页面" width="49%" />
  <img src="docs/screenshots/home.png" alt="首页" width="49%" />
</p>
<p align="center">
  <img src="docs/screenshots/advisor.png" alt="AI 智能体工作台" width="100%" />
</p>

---

## 🏗️ 系统架构

```mermaid
flowchart LR
    U[用户] --> UI[Streamlit 多页面工作台]
    UI --> AGENT[ReAct 智能体 · 17 工具 · HITL · 即时中止]
    AGENT --> GLM[GLM-4-Flash / GLM-4V<br/>Paratera 网关]
    AGENT --> RAG[Self-RAG 个人知识库<br/>GLM-Embedding-3 + BM25 RRF]
    UI --> ENG[四维推荐与拓扑排期引擎<br/>325 方向 · 1026 专业 · 1725 课程]
    RAG --> DB[(Neon PostgreSQL + pgvector)]
    UI --> DB
```

---

## 🚀 快速启动与测试

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\streamlit run app.py
```

运行自动化测试与智能体评测：

```bash
# 全量 82 项单元测试
.venv\Scripts\python -m unittest discover -s tests

# 40 项 Agent 自动化评测基准（ReAct + Self-RAG + HITL + 目标解析）
.venv\Scripts\python -m compass.agent_eval
```

---

## ☁️ 云端部署（Streamlit Cloud Secrets）

```toml
DATABASE_URL = "postgresql://user:password@host:5432/dbname?sslmode=require"
GLM_API_KEY = "sk-你的Key"
GLM_API_BASE_URL = "https://llmapi.paratera.com/v1"
GLM_MODEL = "GLM-4-Flash"
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "你的强密码"
```

首次连接 Neon PostgreSQL 会自动建表并开启 `pgvector` 扩展，向量模型与视觉模型自动从网关探测启用。

---

## 📁 目录结构

```text
├── app.py                   # 登录门禁、首页与导航路由
├── pages/                   # 智能体工作台、个人画像、方向探索、路线与计划、个人知识库、课程库、打卡、报告导出、百科、账号设置
├── admin/12_管理员后台.py    # 账号审计 + Agent 观测与 40 项评测看板
├── compass/                 # 核心包：copilot(ReAct) / knowledge_base(Self-RAG) / engine / agent_eval / database / report_export
├── data/compass/            # 325 方向、1,725 课程、1,026 本硕专业、1,639 职业 JSON 数据
└── tests/                   # 82 项单元测试与回归测试
```

> 说明：推荐分数与学习路线为公开可解释的启发式规划参考，不提供薪资预测，请结合目标岗位真实 JD 判断。
