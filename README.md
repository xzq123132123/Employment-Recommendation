# 🧭 Career Compass 2.0 · 专业就业与学习路线 AI

> 从你的专业出发，找到下一站：先看适合的就业方向，再拿到能执行的学习路线。

**🔗 在线体验**：[employment-recommendation-demo.streamlit.app](https://employment-recommendation-demo.streamlit.app/)

Career Compass 是一个基于 **Streamlit + PostgreSQL + 智谱 GLM** 的个人职业规划与学习路线推荐应用。输入你的**学历、专业、已学课程、技能和兴趣**，它会：

- 从 300 个就业方向中计算匹配度排行；
- 覆盖 17 大类：200 个核心 / 热门就业方向 + 100 个行业细分岗位（细分岗位为整理参考，不是官方职业认定）；
- 检索教育部《普通高等学校本科专业目录（2025年）》的 845 个本科专业 + 《研究生教育学科专业目录（2022年）》的 181 个硕士层次学科专业（共 1026 个）、人社部《中华人民共和国职业分类大典（2022年版）》的 1,639 个细类职业；
- 解释为什么推荐、还缺什么技能；
- 给出四阶段学习路线和 1600 条课程目录：每门课都有 `brief` 简介（全部 1600 条，平均约 286 字），其中 100 门另有完整学习包（核心知识点/练习/验收/搜索关键词）；
- 学习规划：⚡ 快速试算（拖动每周小时看时间线，不保存，可一键升级为正式目标）；🎯 正式目标 · 学习 Agent（一句话目标解析 → 工具调用轨迹 → 可行性诊断 → 周计划 → 打卡自动复盘 → 落后自动重排 → 效果评估 / 运行记录）；首页 hero 内嵌「我的规划路线」5 步引导条（填画像 → 选方向 → 看路线 → 定计划 → 打卡复盘），只在首页显示；
- AI 学习问答：基于当前画像对话式回答“先学什么、这周怎么安排”，GLM 流式输出，还能从对话里更新画像；历史对话按对话保存，可在页面上选择上次的对话框继续；每条回答可 👍/👎，点踩原因会作为下一轮回答的改进提示（反馈学习）；说「我喜欢…/我不喜欢…」会自动写入长期偏好记忆；
- 学习打卡：记录每日打卡、连续天数和阶段里程碑，30 天打卡热力图；打卡只记学习时长，学完整门课需单独确认后才会更新「已学课程」与匹配分；
- 账号系统：账号密码注册登录（登录后数据存 PostgreSQL）、免登录游客模式；
- 管理员后台：查看全部注册账号（筛选 / 导出 CSV / 用户详情 / 导出用户数据）、停用/恢复账号、重置密码、处理密码找回申请、删除账号、查看操作日志；
- 一键导出个人职业与学习规划 Word / PDF 报告。

**技术栈**：Python · Streamlit · pandas · Plotly · PostgreSQL (Neon) · 智谱 GLM (Paratera) · python-docx · ReportLab

## 📸 产品预览

<p align="center">
  <img src="docs/screenshots/login.png" alt="登录页面" width="49%" />
  <img src="docs/screenshots/home.png" alt="首页" width="49%" />
</p>
<p align="center"><sub>登录入口 · 首页</sub></p>

<p align="center">
  <img src="docs/screenshots/advisor.png" alt="AI 学习问答" width="100%" />
</p>
<p align="center"><sub>AI 学习问答</sub></p>

<p align="center">
  <img src="docs/screenshots/course_library.png" alt="课程库 · 完整学习包" width="100%" />
</p>
<p align="center"><sub>课程库 · 完整学习包（学习目标 / 核心知识点 / 练习 / 验收 / 搜索关键词）</sub></p>

## 🏗️ 系统架构

```mermaid
flowchart LR
    U[用户浏览器] --> UI[Streamlit 多页面应用]
    UI --> AUTH[账号登录 / 游客模式 / 管理员登录]
    AUTH --> DB[(Neon PostgreSQL<br/>用户 · 画像 · 打卡 · 对话 · 管理员日志)]
    UI --> ENG[推荐引擎<br/>专业 30% + 基础 30% + 学历 30% + 兴趣 10%]
    ENG --> DATA[JSON 知识库<br/>300 方向 · 1026 专业（本+硕） · 1,639 职业 · 1600 课程]
    UI --> ADVISOR[AI 学习问答<br/>最近 10 轮上下文]
    ADVISOR --> GLM[智谱 GLM-4-Flash<br/>Paratera 网关]
    UI --> REPORT[报告导出<br/>Word / PDF / CSV / JSON]
```

## ✨ 功能页面

| 页面 | 做什么 |
|------|--------|
| 🏠 首页 | 产品介绍、数据总览、热门专业速览、快捷入口 |
| 🧑‍🎓 个人画像 | 选学历 / 专业（1026 个全量可选：本科 845 + 硕士 181，40 个有详细画像）/ 已学课程 / 自评技能 / 兴趣 / 每周时间 |
| 🧭 方向探索 | 双视角：🎯 为我推荐（300 个方向匹配度排行、Top 5 分数拆解与技能缺口）+ 🕸️ 专业方向图谱（40 个专业 × 300 方向的适配矩阵、核心课程） |
| 🗺️ 学习路线 | 一个方向的四阶段课程路线：基础奠基 → 核心进阶 → 项目实战 → 求职冲刺 |
| 📚 课程库 | 1600 门均有简介（可以搜索），按方向 / 阶段 / 难度筛选；课程详情有「🤖 让 AI 学习问答详细介绍这门课」→ 跳转 AI 学习问答并自动提问 |
| 🗓️ 学习规划 | 双视图：📅 周学习计划（按每周可投入时间生成周计划、时间线、里程碑）+ 🎯 目标学习 Agent（自然语言目标解析、可审计的工具调用轨迹、可行性诊断、周计划、打卡后自动复盘/重排、效果评估、运行记录） |
| 💬 AI 学习问答 | 基于画像的对话式问答；消息即时显示 + 思考状态 + GLM 流式输出；你说“我学过 Python / 我学完了某课”会更新画像；🗂️ 历史对话可查看上次对话框并切换，支持 ➕ 新对话；每条回答 👍/👎 反馈（反馈学习）+ 🧠 长期偏好记忆 |
| ✅ 学习打卡 | 每日打卡、连续天数、7 天记录、阶段进度；完成课程后推荐分数实时变化（登录保存到账号，游客仅当前会话） |
| 🛡️ 管理员后台 | 管理员登录后查看全部注册账号、注册/最近登录时间、使用量；可按状态筛选、导出账号列表、查看用户画像/目标/Agent 运行详情并导出该用户数据；可停用 / 恢复账号、重置密码、处理密码找回申请、删除账号，并查看管理员操作日志（只对管理员显示） |
| 📄 报告导出 | 完整 Word / PDF 报告（有活跃目标时含目标学习 Agent 的目标诊断、阶段目标、复盘记录、效果评估）；🎯 只导出当前学习计划 Word / PDF；画像 JSON、周计划 CSV |
| ⚙️ 账号设置 | 修改登录密码、下载我的全部数据 JSON、永久删除账号；用户协议与隐私说明（登录页也可展开查看）；登录页「忘记密码」可提交找回申请 |
| 🎓 专业大全 | 本科 845 + 硕士 181 = 1026 个专业；可按层次（本科/硕士）、学科门类、专业类/类别、关键词筛选；硕士含 120 个学术学位一级学科 + 61 个专业学位类别（其中 31 个仅授硕士） |
| 📖 职业大全 | 国家职业分类大典（2022 年版）全量 1,639 个细类职业，按 8 大类 / 关键词检索 |

## 📖 课程内容与学习包

- 1600 门全部有 `brief` 简介（平均约 286 字，最短 192、最长 335 字；`courses.json` 约 2.14MB；全部进入课程表与搜索）；`content_status` 仅内部保留：`full` 100 门有完整学习包（覆盖 63 个方向），`summary_only` 180 门，`placeholder` 1320 门（不再有内容状态下拉）。
- 完整学习包字段：`learning_pack.objective`（学完能做什么）、`key_content`（核心知识点：每条 1–2 句直接可学的重点）、`outline`（章节顺序与分钟数）、`practice`（动手任务）、`assessment`（自测/验收）、`search_keywords`（自己找资源的关键词）、`resources`（可选起点链接）。
- 学习顺序：`build_learning_plan` 先做**先修拓扑**（跨方向先修也会自动补入），同阶段按**技能缺口覆盖**优先、再按学时；`next_courses` 同样按 先修已满足 → 缺口覆盖 → 阶段 → 学时。
- 完整学习包从 25 扩到 100 门：新增 75 门按默认画像推荐榜的未覆盖方向补齐，top45 各补「核心基础」、top30 再补「工具与案例」；覆盖 63 个方向，原 25 门精品包保留。
- 课程详情按钮把 `advisor_prefill` 写入会话并 `switch_page` 到 AI 学习问答；AI 的 `_find_course` / `_course_detail_answer` 识别课程并回答学习包的核心知识点（没有学习包的课用 `brief`）。

## 🚀 本地运行

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\streamlit run app.py
```

浏览器打开 `http://localhost:8501`。

可选：设置环境变量 `GLM_API_KEY` 后，「AI 学习问答」会通过并行科技 Paratera 的 OpenAI 兼容网关（`https://llmapi.paratera.com/v1`，默认模型 `GLM-4-Flash`）调用 GLM 润色回答；不设置时使用本地知识引擎回答。

## ☁️ Streamlit Community Cloud + PostgreSQL

云端部署时，在 Streamlit Cloud → App settings → **Secrets** 里配置：

```toml
DATABASE_URL = "postgresql://user:password@host:5432/dbname?sslmode=require"
```

配置 `DATABASE_URL` 后，账号注册/登录、个人画像、学习打卡、AI 学习问答对话、目标学习 Agent 都使用 PostgreSQL。首次连接会自动建表：`cc_users`、`cc_profiles`、`cc_checkins`、`cc_completed_courses`、`cc_advisor_messages`、`cc_advisor_feedback`、`cc_user_memory`、`cc_admin_logs`、`cc_password_reset_requests`、`cc_learning_goals`、`cc_agent_runs`、`app_settings`。不配置 `DATABASE_URL` 时账号登录不可用，但可用下方游客模式。

智谱 GLM API Key 可以放数据库 `app_settings` 表（服务端读取，不返回前端）：

```sql
INSERT INTO app_settings (key, value) VALUES ('glm_api_key', 'sk-你的key')
ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now();
```

也可放 Streamlit Secrets：`GLM_API_KEY`、`GLM_API_BASE_URL`、`GLM_MODEL`；读取顺序：Secrets / 环境变量优先（快路径，不连库），未配置时再查数据库 `app_settings`。默认 Base URL 为 `https://llmapi.paratera.com/v1`，默认模型 `GLM-4-Flash`。

**登录 + 游客模式**：打开页面先显示登录界面（账号 + 密码，密码用 PBKDF2-SHA256 哈希存 `cc_users`，可在「注册账号」tab 注册）。登录后画像、学习打卡按 `user_id` 保存到 PostgreSQL，换设备登录也能找回。登录框下方有「👤 游客模式 · 不登录直接使用（数据不保存）」按钮：游客的画像、打卡、已学课程只存在当前浏览器会话的 `st.session_state`，刷新或关闭即清空，不写入数据库。还可在 Streamlit Secrets 加 `APP_ACCESS_CODE = "你的口令"` 作为访问前口令。

**管理员登录**：登录页有「管理员登录」tab。在 Streamlit Secrets 设置 `ADMIN_USERNAME`（不设默认 `admin`）和 `ADMIN_PASSWORD` 后即可登录；登录后侧栏出现「管理员后台」，可查看全部 `cc_users` 注册账号（注册时间、最近登录、打卡/已学/对话/学习目标/Agent 运行数）、按状态筛选并导出账号列表、查看并导出单个用户详情、停用/恢复账号、重置密码、处理密码找回申请、删除账号，并查看 `cc_admin_logs` 中的管理员操作记录。停用账号无法登录（会提示「该账号已被管理员停用」），数据保留。

## 🧮 推荐分数怎么算

综合匹配度 = **专业匹配 30% + 已有基础 30% + 学历匹配 30% + 兴趣匹配 10%**

| 维度 | 计算方式 |
|------|----------|
| 专业匹配 | 内置「专业—方向适配矩阵」的 0–100 分，例如：计算机科学与技术 → 后端开发 = 95 |
| 已有基础 | 已学课程覆盖方向核心技能的比例 × 70% + 自评技能覆盖比例 × 30% |
| 学历匹配 | 达到最低学历门槛 = 100；差一档 = 55；差两档及以上 = 20 |
| 兴趣匹配 | 勾选的方向类别 = 100；未填 = 60（中性）；选了其他类别 = 25 |

每条推荐都会给出：分数拆解、匹配理由、已具备的核心技能、缺失技能与推荐岗位。
> 这是启发式参考分，不是官方职业测评，也不构成就业承诺；课程信息为整理示例，请以真实 JD 为准。本项目不提供薪资数据。

## 📁 项目结构

```
career-compass-v2/
├── app.py                      # 首页 + st.navigation 路由
├── pages/
│   ├── 1_个人画像.py
│   ├── 2_就业方向推荐.py      # 方向探索：为我推荐 + 专业方向图谱（合并）
│   ├── 3_学习路线.py
│   ├── 4_课程库.py
│   ├── 6_学习计划.py           # 学习规划：周学习计划 + 目标学习 Agent（合并）
│   ├── 7_报告导出.py
│   ├── 8_专业大全.py
│   ├── 9_职业大全.py
│   ├── 10_AI学习顾问.py
│   ├── 11_学习打卡.py
│   └── 14_账号设置.py
├── admin/
│   └── 12_管理员后台.py        # 不在 pages/ 自动发现目录，仅管理员登录后由 st.navigation 注册
├── archive/
│   ├── 5_专业方向图谱.py        # 旧页：内容已并入方向探索，不在导航
│   └── 13_目标学习Agent.py      # 旧页：内容已并入学习规划，不在导航
├── compass/                    # Career Compass 核心包
│   ├── data.py                 # JSON 知识库加载
│   ├── engine.py               # 推荐打分、技能缺口、学习计划
│   ├── report.py               # Markdown 报告生成
│   ├── report_export.py        # Word (.docx) / PDF 排版导出
│   ├── advisor.py              # AI 学习问答（本地问答 + 可选智谱 GLM）
│   ├── goal_agent.py           # 目标学习 Agent（目标拆解/复盘/重排）
│   ├── agent_loop.py           # 目标学习 Agent：目标解析、工具注册表、决策循环、效果评估
│   ├── auth.py                 # 账号注册/登录、PBKDF2 密码哈希
│   ├── progress.py             # 学习打卡 / 进度（登录写 PostgreSQL，游客走会话）
│   ├── database.py             # PostgreSQL 数据层（云端）
│   ├── state.py                # 会话状态（个人画像）
│   └── ui.py                   # 共用 UI 组件
├── data/compass/
│   ├── majors.json             # 40 个专业
│   ├── directions.json         # 300 个就业方向
│   ├── courses.json            # 1600 条课程目录（686 项技能，33226 学时；100 门有完整 learning_pack）
│   ├── major_catalog_2025.json # 教育部 2025 本科专业目录 845 条
│   ├── graduate_catalog_2022.json # 研究生教育学科专业目录（2022年）181 条：学术学位 120 + 专业学位 61
│   └── occupation_catalog_2022.json # 职业分类大典 1,639 条
├── assets/style.css            # 全局视觉系统
└── .streamlit/config.toml      # 浅色主题
```

## 🗂️ 知识库字段

**directions.json**：`id / name / category / icon / tagline / description / min_education / outlook / core_skills / entry_roles`

**majors.json**：`id / name / category / degree / summary / core_course_ids / direction_fit`（专业→方向适配度 0–100）

**courses.json**：`id / name / stage(1-4) / hours / level / summary / skills / directions / prereq`

**major_catalog_2025.json**：`no / code / name / major_class / discipline`（教育部《普通高等学校本科专业目录（2025年）》，12 门类、93 专业类、845 种专业）

**graduate_catalog_2022.json**：`no / code / name / major_class / discipline / degree_type / only_master / direction_fit`（教育部《研究生教育学科专业目录（2022年）》；14 个学科门类、181 条：120 个学术学位一级学科 + 61 个专业学位类别，其中 31 个仅可授硕士；`degree` 标为「硕士」；181 条全部有启发式 `direction_fit`）

**occupation_catalog_2022.json**：`code / name / group_code / group_name`（《中华人民共和国职业分类大典（2022年版）》，8 大类、1,639 个细类职业）

想新增专业、方向或课程：直接改 `data/compass/*.json` 即可，页面和推荐引擎自动生效。

## 📚 方向与趋势参考

- [国家大学生就业服务平台：121 个新职业里的就业风向标](https://xgc.ncss.cn/ncss/jydt/jy/202611/20261112/2293984057.html)
- [新华社：2026 中国数字经济急需紧缺人才目录](https://app.xinhuanet.com/news/article.html?articleId=2026072599408ba4df2143e7bafdf46d7c699254)
- [新华深读：十个维度看未来五年我国职业新图景](https://www.ceweekly.cn/news/important/2025/1128/485022.html)
- [科技日报：科技催生令人心动新职业](https://www.workercn.cn/c/2025-12-19/8688442.shtml)
- [学信网：研究生教育学科专业目录（2022年）](https://www.chsi.com.cn/kyzx/jybzc/202209/20220913/2293267493.html)

以上为公开报告整理的方向参考，不是官方职业认定。
300 方向数据质量复核与修复记录见 [docs/direction_quality_audit.md](docs/direction_quality_audit.md)。

## 🤖 目标学习 Agent 的循环

- `compass/agent_loop.py` 把目标学习 Agent 组织成可审计的 **plan → act → observe** 循环：`parse_goal_text` 从中文目标中解析方向、期限和每周投入；`ToolRegistry` 暴露 `get_profile / recommend_directions / search_courses / build_learning_plan / evaluate_goal` 五个有 JSON Schema 的工具；每一步的 thought、tool、arguments、observation 都写进 `steps`。
- 有 GLM Key 时可由 LLM 在允许的工具中选择下一步（`decision_source: llm+policy`）；没有 Key 或调用失败自动回退规则策略（`rule`），不会影响主流程。
- 有 GLM Key 时 `parse_goal_text_llm` 还会抽取复杂约束（如“在职备考”“预算有限”）并生成 `clarification_questions`；无 Key 用规则解析并明确列出 `assumptions`，不把猜测当用户原话。
- 每次运行保存到 `cc_agent_runs`（登录用户）或会话 `agent_runs`（游客），`学习规划 → 目标学习 Agent` 可展开「🪜 Agent 执行轨迹」与「🗂️ Agent 运行记录」。
- 短期记忆：`summarize_agent_memory` 读最近 `cc_agent_runs`，给出历史通过率；用户说“重新排一下计划”这类省略方向的话会沿用上次目标方向（`memory_used` 计入本次 run）。
- 护栏：`guardrails` 记录 max_steps、steps_used、LLM 调用次数预算（3 次）和 tool_errors；未知工具、异常、无效 LLM JSON 都回退并写 step。
- 主动提醒：`build_goal_nudges` 在打开页 / 打卡后检查：进度落后、连续 3 天没打卡、7 天内到期、周复盘日，在「学习规划 → 目标学习 Agent」顶部提示。
- 评估集：`compass/agent_eval.py` 有 24 条目标说法（数字 / 中文数字 / 月 / 天 / 年），测方向、周数、每周小时与 5 步工具成功；当前 24/24 通过。
- 学习打卡后会自动调用 `auto_review_after_checkin`：`review_goal` → 若「落后」→ `replan_goal`，并把摘要写进打卡成功提示；不需要用户再点按钮。
- 效果评估：`evaluate_goal_health` 给出完成率、时间进度、进度差、风险（低/中/高）和在轨判断；`evaluate_plan` 给出可行性。

## 📌 说明

- 这是一个学习规划类应用：内置知识库、适配矩阵、分数规则都是项目内置的整理示例，不是实时招聘数据。
- 推荐逻辑全部公开可解释：看「方向探索 → 为我推荐 → 评分说明」。
- 性能：报告导出页用 `st.cache_data` 缓存报告 / Word / PDF 生成（同输入二次进入本地 1.23s → 0.27s）。
