# -*- coding: utf-8 -*-
"""个人求职知识库（方案 B：向量 + BM25 混合检索与智能体联动）单元测试。"""
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from docx import Document

from compass.copilot import run_copilot_turn
from compass.knowledge_base import (
    add_kb_document,
    backfill_kb_embeddings,
    chunk_text,
    extract_text_from_file,
    list_kb_documents,
    remove_kb_document,
    reset_guest_kb,
    search_kb,
)
from compass.state import DEFAULT_PROFILE


class TestKnowledgeBase(unittest.TestCase):
    def setUp(self):
        reset_guest_kb()

    def tearDown(self):
        reset_guest_kb()

    def test_extract_docx_and_chunk(self):
        doc = Document()
        doc.add_paragraph("我的后端实习项目：使用 FastAPI 和 Redis 搭建了高并发秒杀系统。")
        buf = io.BytesIO()
        doc.save(buf)
        txt = extract_text_from_file("resume.docx", buf.getvalue())
        self.assertIn("FastAPI", txt)
        self.assertIn("Redis", txt)
        chunks = chunk_text(txt, chunk_size=200)
        self.assertGreaterEqual(len(chunks), 1)

    def test_extract_docx_textboxes_without_fallback_duplication(self):
        import zipfile

        # 模拟常见 Word/WPS 简历模板：正文全部在 mc:AlternateContent (Choice + Fallback) 的 w:txbxContent 文本框里
        xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
                    xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
                    xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
                    xmlns:v="urn:schemas-microsoft-com:vml">
          <w:body>
            <w:p>
              <w:r>
                <mc:AlternateContent>
                  <mc:Choice Requires="wps">
                    <w:drawing>
                      <wps:txbx>
                        <w:txbxContent>
                          <w:p><w:r><w:t>个人简历 · 后端开发工程师</w:t></w:r></w:p>
                          <w:p><w:r><w:t>熟练掌握 Python、Docker 与 PostgreSQL</w:t></w:r></w:p>
                        </w:txbxContent>
                      </wps:txbx>
                    </w:drawing>
                  </mc:Choice>
                  <mc:Fallback>
                    <w:pict>
                      <v:shape>
                        <v:textbox>
                          <w:txbxContent>
                            <w:p><w:r><w:t>个人简历 · 后端开发工程师</w:t></w:r></w:p>
                            <w:p><w:r><w:t>熟练掌握 Python、Docker 与 PostgreSQL</w:t></w:r></w:p>
                          </w:txbxContent>
                        </v:textbox>
                      </v:shape>
                    </w:pict>
                  </mc:Fallback>
                </mc:AlternateContent>
              </w:r>
            </w:p>
          </w:body>
        </w:document>"""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", xml.encode("utf-8"))
        txt = extract_text_from_file("textbox_resume.docx", buf.getvalue())
        self.assertIn("后端开发工程师", txt)
        self.assertIn("PostgreSQL", txt)
        # 必须跳过 mc:Fallback，不能重复提取两次
        self.assertEqual(txt.count("后端开发工程师"), 1)
        self.assertEqual(txt.count("PostgreSQL"), 1)

    def test_hybrid_vector_and_bm25_rrf_search(self):
        # 模拟向量模型：第 1 段偏向 [1, 0]（Redis缓存优化），第 2 段偏向 [0, 1]（前端Vue组件）
        def fake_embed(texts):
            vecs = []
            for t in texts:
                if "Redis" in t or "延迟" in t or "缓存" in t:
                    vecs.append([0.98, 0.05])
                else:
                    vecs.append([0.05, 0.98])
            return vecs, "mock-embedding-3"

        d1 = add_kb_document(
            "我的后端简历",
            "核心项目：使用 Redis 多级缓存与分布式锁，将接口响应延迟从 500ms 降至 35ms，支持 Docker 容器化部署。",
            category="简历",
            embed_fn=fake_embed,
        )
        d2 = add_kb_document(
            "前端笔记",
            "Vue3 响应式原理与 Pinia 状态管理组件封装笔记。",
            category="学习笔记",
            embed_fn=fake_embed,
        )
        self.assertTrue(d1["has_vectors"])
        self.assertEqual(len(list_kb_documents()), 2)

        # 用语义相近词查询（模拟向量检索命中）
        res = search_kb("高并发缓存性能优化", top_k=2, query_embed_fn=lambda q: [0.99, 0.02])
        self.assertEqual(res["mode"], "hybrid_vector")
        self.assertEqual(res["hits"][0]["title"], "我的后端简历")
        self.assertGreater(res["hits"][0]["vec_score"], 0.9)

        # 删除文档
        remove_kb_document(d2["doc_id"])
        self.assertEqual(len(list_kb_documents()), 1)

    def test_bm25_fallback_and_backfill_and_agent_linkage(self):
        # 无向量入库 -> BM25 检索 + 后续一键补全向量
        add_kb_document(
            "校招简历",
            "实习经历：独立开发订单微服务，熟练使用 Docker、Redis、Linux 与 Git 完成线上灰度发布。",
            category="简历",
            embed_fn=lambda texts: (None, ""),
        )
        res_bm25 = search_kb("订单微服务 Redis", top_k=2)
        self.assertEqual(res_bm25["mode"], "bm25")
        self.assertEqual(res_bm25["hits"][0]["title"], "校招简历")

        cnt, _ = backfill_kb_embeddings(embed_fn=lambda texts: ([[0.5, 0.5] for _ in texts], "mock-bge-m3"))
        self.assertEqual(cnt, 1)
        self.assertTrue(list_kb_documents()[0]["has_vectors"])

        # 智能体自动联动个人知识库简历：1) 模拟面试定制简历深挖题  2) JD 诊断自动并入简历技能
        turn_iv = run_copilot_turn("按后端开发给我开一场模拟面试", profile=DEFAULT_PROFILE)
        self.assertTrue(any(q["topic"] == "简历项目深挖" for q in turn_iv["interview_state"]["questions"]))

        turn_jd = run_copilot_turn(
            "岗位职责与任职要求：招聘后端开发实习生，熟悉 Java、Docker、Redis、Linux、Git、SQL",
            profile=DEFAULT_PROFILE,
        )
        jd_card = next(c for c in turn_jd["cards"] if c["type"] == "jd_gap")
        self.assertIn("Docker", jd_card["matched_skills"])
        self.assertIn("Redis", jd_card["matched_skills"])

        turn_kb = run_copilot_turn("查一下我个人知识库里关于订单微服务的内容", profile=DEFAULT_PROFILE)
        self.assertEqual(turn_kb["steps"][0]["tool"], "search_personal_kb")
        self.assertEqual(turn_kb["artifact"]["type"], "kb_sources")


if __name__ == "__main__":
    unittest.main()
