# 300 个就业方向 · 质量复核与修复记录

## 复核发现（修复前）

1. **结构性硬伤：最后 100 个方向的 `direction_fit` 是类别级批量复制**  
   为了从 200 凑到 300，同类别第一个方向的适配分被 ×0.9 套给该类别所有新方向。  
   结果：默认画像 Top 20 里混进 10 个最后新增的方向；15 个新方向同为 86 分 `major_score`，45 个只有 20 分。
2. 若干 `core_skills` 近重复：`incident_responder` 与 `cyber_ops` 5/5 相同；`credit_analyst` 与 `credit_risk` 5/5 相同；`industrial_robot_engineer` 与 `robotics_integration` 4/5 相同；`business_analyst_ops` 与 `financial_data_analyst` 4/5 相同等。
3. 最后 100 条 description / outlook / tagline 全量同模板，存在「服务服务业领域」病句和同义反复。
4. 名称与分类问题：`低空经济 / 无人机` 不是岗位名；`商务拓展 BD` 中英混写；`汽车造型设计师` 错放制造类；`AI 安全与治理` 应为 `AI 安全工程师`；`diplomat` 与外事专员不对应。
5. 模板把岗位名当技能：`药品注册`、`医学编辑`、`营销运营`、`销售运营`、`产品营销`、`客服运营`、`编剧` 等。

## 已做的修复

- 最后 100 个方向 `major_fit` 全部改成**语义父方向**（如 platform_engineer→devops、dba→data_eng、pediatrician→clinical_medicine）×0.88 计算；无父方向证据的落到默认 20，不再冒充高适配。
- 13 组近重复 `core_skills` 重做；空泛阅读词、把岗位名当技能、非技能词（`开源社区参与指南`）全部移除并补到对应课程。
- 100 条 description / tagline 全部逐条重写（100/100 唯一）；outlook 按 12 个类别分别给出行业前景说明，不再是统一免责句。
- 10 个名称统一为岗位名（留用 id，更新展示名），`diplomat` 的 id 同步为 `foreign_affairs_officer`（课程和 major_fit 引用同步）。
- `公共营养师` 与 `健康管理` 的 core_skills 完全相同，已拆分。
- 新增数据质量测试：id/name 唯一、100 条 layer=细分岗位、core_skills 无重复集合、最后 100 个进入 Top 20 的数目不超过 10。

## 复核后

- 300 条 id、name 唯一；300 个 core_skills 集合互不相同；全部 core_skills 可达。
- 最后 100 个 `major_score`: 86 分仅 3 个（临床医学的儿科/全科/麻醉），不再普遍 86。
- 默认画像 Top 20 中最后 100 个方向：10 → 7；第一名仍为后端开发 82.4。
- 22 个单元测试通过，全部 AppTest 页面无异常。
- 说明：300 个为「就业方向池」，最后 100 个标为「细分岗位」，是公开行业信息整理参考，并非人社部官方职业认定。

## 第二轮：全部 300 条逐条复核（含前 200 条）

- 第 120–199 条的 79 条 description / outlook / tagline 原来仍是统一模板，已逐条重写；这 80 条标为 `layer: 热门细分方向`，最后 100 条为 `layer: 细分岗位`，前 120 条为核心方向。现在 300 条 description、tagline 全部唯一。
- `ai_safety_governance`：补入 AI 安全评测、模型红队、对抗样本等真正的安全工程技能，不再只是伦理治理。
- `ai_product`：补入 AI 产品设计、LLM 应用、Prompt Engineering 等 AI 产品专属能力。
- `hrbp`：补入组织发展、人才盘点、员工关系，不再和通用「人力资源」只差一项。
- `cloud_architect` 与 `platform_engineer`：分别侧重云架构/多云容灾 与 内部开发者平台/工具链，技能重合度从 0.86 降至明显区分。
- `landscape_architecture` 从「农林牧渔」改到「设计」。
- `ux_research`、`medical_imaging`、`public_health` 的近义重复技能已改为更准确的技能名。
- 复核后：300 条 description/tagline 唯一；300 个 core_skills 集合互不相同、全部可达；core 技能 686 项。
