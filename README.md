# 🧭 Career Compass 2.0 · AI 自主职业规划与学习路线智能体

> 从你的专业与真实简历出发，到可执行的求职与学习闭环：既支持「自主规划智能体」一句话驱动全流程，也支持结构化表单与个人求职知识库（Neon pgvector + GLM-Embedding-3 混合检索）。

**🔗 在线体验**：[employment-recommendation-demo.streamlit.app](https://employment-recommendation-demo.streamlit.app/)

Career Compass 是一个基于 **Streamlit + Neon PostgreSQL (pgvector) + 智谱 GLM（Paratera 网关）** 的 AI 职业规划与求职辅导智能体应用。

### ✨ 核心亮点

- **🤖 自主规划智能体工作台（ReAct Function Calling + 动态交付物画布）**
  - 内置 **16 项真实可执行工具**，一句话自主多步规划：改画像、测算 325 个就业方向、对比方向预计周数、全库搜课、制定/复盘/重排学习目标、记录打卡、导出 Word/PDF 报告；
  - **求职实战能力**：真实岗位 **JD 缺口诊断**、**1v1 模拟岗位面试与实时评分**、**3 题交互式随堂技能小测**、**STAR 法则简历项目改写**；
  - **右侧动态交付物画布（Artifacts）** 与左侧对话实时联动，思考轨迹透明可见，支持 **「⏹️ 停止分析」** 随时即时中止后台推理，支持历史对话切换、👍/👎 反馈学习与 🧠 跨会话长期偏好记忆。
- **🗂️ 个人求职知识库（Neon pgvector + GLM-Embedding-3 + 中文 BM25 混合检索）**
  - 独立宽屏管理页，支持上传 **PDF / Word（兼容 WPS/Word 文本框与嵌套表格）/ Markdown / TXT** 或直接粘贴简历、目标 JD、学习笔记与面经；
  - 入库自动按段落滑窗切片并调用 `GLM-Embedding-3` 向量化写入 Neon PostgreSQL（`pgvector`），提问时自动做 **余弦相似度 + 中文 BM25 RRF 混合检索**；
  - 支持 **在线修改标题/分类/正文**（保存后自动重切片并重算向量）、切片预览与一键删除；模拟面试官与 JD 缺口分析会自动检索并联动你上传的真实简历项目。
- **🎯 双模式规划流程（目标明确 vs 探索定位）**
  - 在「个人画像」中选择 **🎯 期望岗位**（325 方向可选，最多 3 个）→ 保存后**跳过岗位推荐，直接进入「路线与计划」**拆解技能缺口与周排期，AI 智能体也默认聚焦你的期望岗位；
  - 未选择期望岗位 → 保存后进入「方向探索」，按透明四维打分模型从 **325 个精选就业方向** 中为你推荐匹配排行。
- **📚 全学科专业、职业与分阶段课程知识库**
  - **325 个精选就业方向**（覆盖 17 大类，包含大模型/智能体/LLMOps、全栈/鸿蒙、具身智能/自动驾驶/车联网、低空经济/商业航天、IC 验证/FPGA/封测 EDA、AI 制药/CRA、游戏策划/TA、虚拟电厂/双碳、TikTok 出海/投流等 2024–2026 高热赛道）；
  - **1,026 个官方专业目录**（教育部 2025 本科 845 个 + 2022 研究生 181 个）+ **1,639 个国家职业分类大典细类职业**；
  - **1,725 门分阶段课程**（全部含简介，其中 **181 门精品完整学习包**覆盖 78 个热门方向，含目标/核心知识点/大纲/实操/验收/检索词）。
- **🔐 账号同步、游客权限隔离与管理员后台**
  - 注册登录后云端同步全部画像、知识库、学习目标、打卡与历史对话；
  - **游客浏览模式**可免费体验方向探索、路线计划、课程库与专业职业百科；**AI 智能体对话与个人知识库仅对登录账号开放**；
  - 管理员后台支持账号管理、数据导出、停用/恢复、重置密码、密码找回审核与操作审计日志。

**技术栈**：Python · Streamlit · pandas · Plotly · PostgreSQL / pgvector (Neon) · 智谱 GLM-4-Flash & GLM-Embedding-3 (Paratera) · pypdf · python-docx · ReportLab

---

## 📸 产品预览

<p align="center">
  <img src="docs/screenshots/login.png" alt="登录页面" width="49%" />
  <img src="docs/screenshots/home.png" alt="首页" width="49%" />
</p>
<p align="center"><sub>登录入口 · 首页</sub></p>

<p align="center">
  <img src="docs/screenshots/advisor.png" alt="AI 智能体工作台" width="100%" />
</p>
<p align="center"><sub>AI 智能体工作台</sub></p>

<p align="center">
  <img src="docs/screenshots/course_library.png" alt="课程库 · 完整学习包" width="100%" />
</p>
<p align="center"><sub>课程库 · 完整学习包（学习目标 / 核心知识点 / 练习 / 验收 / 搜索关键词）</sub></p>

---

## 🏗️ 系统架构

```mermaid
flowchart LR
    U[用户浏览器] --> UI[Streamlit 多页面工作台]
    UI --> AUTH[账号登录 / 游客浏览 / 管理员]
    AUTH --> DB[(Neon PostgreSQL + pgvector<br/>用户 · 画像 · 知识库向量 · 打卡 · 对话 · Agent 运行)]
    UI --> ENG[四维推荐与排期引擎<br/>专业 30% + 技能基础 30% + 学历 30% + 兴趣/期望 10%]
    ENG --> DATA[结构化知识库<br/>325 方向 · 1,026 专业 · 1,639 职业 · 1,725 课程]
    UI --> AGENT[自主规划智能体 ReAct<br/>16 项工具 · 动态交付物画布 · 即时中止]
    AGENT --> GLM[智谱 GLM-4-Flash<br/>Paratera 网关]
    AGENT --> RAG[个人知识库混合检索<br/>GLM-Embedding-3 向量 + 中文 BM25 RRF]
    RAG --> DB
    UI --> REPORT[报告导出<br/>Word / PDF / CSV / JSON]
```

---

## ✨ 功能页面一览

| 导航分组 | 页面 | 核心能力 |
|---------|------|----------|
| 开始 | 🏠 首页 | 5 步规划进度条（设期望岗位后自动跳过选方向）、全库数据看板、对话式/表单式双入口 |
| 开始 | ✨ AI 智能体工作台 | 左侧多步 ReAct 对话（含工具轨迹、流式输出、⏹️ 停止分析、历史会话、👍/👎 反馈学习）+ 右侧动态交付物画布 / 我的总览（会话缓存零卡顿切换） |
| 开始 | 🧑‍🎓 个人画像 | 学历、1,026 个本硕专业、**🎯 期望岗位（最多 3 个）**、已学课程、自评技能、兴趣与每周时间；设期望岗位直达路线规划，未设直达岗位推荐 |
| 规划与执行 | 🧭 方向探索 | 双视角：🎯 为我推荐（325 方向匹配排行、Top 5 拆解与缺口）+ 🕸️ 专业方向图谱（40 核心专业适配矩阵） |
| 规划与执行 | 🗺️ 路线与计划 | 合并四阶段课程路线 + 周排期甘特时间线 + 正式目标复盘/重排看板；设期望岗位时顶部一键切换对比 |
| 规划与执行 | ✅ 学习打卡 | 每日学习打卡、连续天数、30 天热力图、阶段里程碑、课程完成确认与进度自动复盘 |
| 规划与执行 | 📄 报告导出 | 一键导出排版精美的完整职业与学习规划 **Word (.docx) / PDF** 报告、纯学习计划、画像 JSON 与周计划 CSV |
| 资源与账号 | 🗂️ 个人知识库 | 宽屏管理简历 / 目标 JD / 笔记 / 面经（上传 PDF/DOCX/MD/TXT 或粘贴、在线修改正文自动重切片重算向量、切片预览、删除，登录后开放） |
| 资源与账号 | 📚 课程库 | 1,725 门分阶段课程检索（181 门完整学习包），支持按方向/阶段/难度筛选，登录后可一键在 AI 工作台深入讲解 |
| 资源与账号 | 📖 专业与职业百科 | 合并 1,026 个本硕专业目录 + 1,639 个国家职业分类大典细类职业检索 |
| 资源与账号 | ⚙️ 账号设置 | 修改密码、导出个人全部数据 JSON、管理 🧠 长期记忆、永久删除账号、用户协议与隐私说明 |
| 管理 | 🛡️ 管理员后台 | 仅管理员可见：全量账号统计与导出、停用/恢复、重置密码、处理找回申请、审计日志 |

---

## 🚀 本地运行

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\streamlit run app.py
```

浏览器打开 `http://localhost:8501`。

运行全部单元测试（当前 **78 项**全通过）：

```bash
.venv\Scripts\python -m unittest discover -s tests
```

---

## ☁️ Streamlit Community Cloud + Neon PostgreSQL 部署

在 Streamlit Cloud → App settings → **Secrets** 中配置：

```toml
DATABASE_URL = "postgresql://user:password@host:5432/dbname?sslmode=require"
GLM_API_KEY = "sk-你的Paratera或智谱Key"
# 可选（默认值如下）
GLM_API_BASE_URL = "https://llmapi.paratera.com/v1"
GLM_MODEL = "GLM-4-Flash"
# 可选：管理员后台登录凭据
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "你的强密码"
# 可选：站点访问口令
# APP_ACCESS_CODE = "你的口令"
```

- 首次连接 Neon PostgreSQL 会自动建表（含 `cc_users`、`cc_profiles`、`cc_checkins`、`cc_completed_courses`、`cc_advisor_messages`、`cc_advisor_feedback`、`cc_user_memory`、`cc_learning_goals`、`cc_agent_runs`、`cc_user_kb_docs`、`cc_user_kb_chunks`、`cc_admin_logs`、`cc_password_reset_requests`、`app_settings`），并自动开启 `CREATE EXTENSION IF NOT EXISTS vector`（`pgvector`）。
- 向量模型会自动从当前网关探测并启用 `GLM-Embedding-3`；若需单独指定向量网关，可额外配置 `EMBEDDING_API_KEY`、`EMBEDDING_BASE_URL`、`EMBEDDING_MODEL`。

---

## 🧮 推荐分数怎么算

综合匹配度 = **专业匹配 30% + 已有基础 30% + 学历匹配 30% + 兴趣匹配 10%**（若在个人画像中设为「🎯 期望岗位」，额外给予目标意图加权并优先聚焦规划）

| 维度 | 计算方式 |
|------|----------|
| 专业匹配 | 内置「专业—方向适配矩阵」0–100 分（覆盖全部 1,026 个本硕专业 × 325 方向） |
| 已有基础 | `max(已学课程技能覆盖 × 70% + 自评技能覆盖 × 30%, 总技能覆盖 × 85%)`，兼顾系统修课与通过简历/自评录入的技能 |
| 学历匹配 | 达到最低学历门槛 = 100；差一档 = 55；差两档及以上 = 20 |
| 兴趣匹配 | 勾选方向类别或设为期望岗位 = 100；未填 = 60（中性）；选了其他类别 = 25 |

> 以上为公开可解释的启发式参考模型，不是官方职业测评或就业承诺；本项目不提供薪资预测数据，课程信息请结合目标岗位真实 JD 判断。

---

## 📁 项目结构

```text
Career Radar/
├── app.py                           # 登录门禁 + 首页 + st.navigation 路由
├── pages/
│   ├── 1_个人画像.py                # 学历、专业、期望岗位、课程、技能与双模式分流
│   ├── 2_就业方向推荐.py            # 方向探索：325 方向匹配排行 + 专业方向图谱
│   ├── 3_学习路线.py                # 路线与计划：四阶段路线 + 周排期 + 目标复盘看板
│   ├── 4_课程库.py                  # 1,725 门课程目录与 181 门完整学习包
│   ├── 7_报告导出.py                # Word / PDF / CSV / JSON 规划报告导出
│   ├── 8_专业大全.py                # 专业与职业百科（1,026 本硕专业 + 1,639 国家职业）
│   ├── 10_AI学习顾问.py             # AI 自主规划智能体工作台 + 动态交付物画布
│   ├── 11_学习打卡.py               # 每日打卡、30 天热力图与阶段里程碑
│   ├── 14_账号设置.py               # 改密、数据导出、长期记忆管理、注销与协议
│   └── 15_个人知识库.py             # 个人求职知识库（上传 / 在线修改 / 删除 / 切片预览）
├── admin/
│   └── 12_管理员后台.py             # 管理员专属后台（仅管理员登录后注册）
├── compass/                         # 核心引擎与智能体包
│   ├── copilot.py                   # 16 工具原生 GLM Function Calling ReAct 智能体
│   ├── knowledge_base.py            # 个人知识库（PDF/DOCX 文本框解析 + pgvector + BM25 RRF）
│   ├── engine.py                    # 四维推荐打分、技能缺口与拓扑周排期引擎
│   ├── goal_agent.py                # 学习目标拆解、复盘与落后重排
│   ├── agent_loop.py                # Agent 运行轨迹、评估与主动提醒
│   ├── advisor.py                   # 本地知识库问答与 GLM 流式通道
│   ├── database.py                  # Neon PostgreSQL + pgvector 持久化层
│   ├── auth.py / account.py         # 注册登录（PBKDF2-SHA256）、找回申请与账号管理
│   ├── user_memory.py / feedback.py # 跨会话长期偏好记忆与 👍/👎 反馈学习
│   ├── progress.py / state.py       # 打卡进度、会话状态与缓存失效
│   ├── report.py / report_export.py # Markdown / Word (.docx) / PDF 报告生成
│   └── data.py / ui.py / legal.py   # 知识库加载、全局 UI 组件与协议文案
├── data/compass/
│   ├── directions.json              # 325 个精选就业方向
│   ├── courses.json                 # 1,725 门分阶段课程（181 门完整学习包）
│   ├── majors.json                  # 40 个核心专业详细画像
│   ├── major_catalog_2025.json      # 教育部 2025 本科专业目录（845 条）
│   ├── graduate_catalog_2022.json   # 教育部 2022 研究生学科专业目录（181 条）
│   └── occupation_catalog_2022.json # 2022 国家职业分类大典（1,639 条）
├── tests/                           # 78 项单元测试与回归测试
├── assets/style.css                 # 全局现代 SaaS 视觉样式
└── .streamlit/config.toml           # Streamlit 浅色主题配置
```
