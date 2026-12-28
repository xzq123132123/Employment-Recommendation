# -*- coding: utf-8 -*-
"""个人求职知识库（方案 B）：Neon pgvector + 远程 Embedding 向量 + 中文 BM25 混合检索（RRF）。

特性：
1. 零额外服务器：登录用户存现有 Neon PostgreSQL（自动启用 pgvector 列 + JSONB 兼容），游客存会话。
2. 自动探测当前网关（如并行科技 Paratera / 智谱 / 硅基流动）下可用的 `/v1/embeddings` 向量模型；
   若账号已开通向量模型，自动启用「向量余弦 + 中文 BM25 混合检索（RRF 融合）」；
   若暂未开通向量模型，自动平滑降级为 BM25 文本检索，绝不报错。
3. 支持解析 PDF (`pypdf`)、Word (`.docx`)、Markdown、TXT、CSV、JSON 与直接粘贴文本。
"""
from __future__ import annotations

import importlib
import io
import math
import re
import time
import uuid
from collections import Counter
from datetime import datetime

from . import database as _db

if not hasattr(_db, "load_kb_doc_raw_text_db"):
    importlib.reload(_db)

from .database import (
    delete_kb_doc_db,
    get_embedding_api_key,
    get_embedding_base_url,
    get_embedding_model,
    is_database_configured,
    is_pgvector_available,
    list_kb_docs_db,
    load_kb_chunks_db,
    load_kb_doc_raw_text_db,
    save_kb_doc_db,
)

KB_CATEGORIES = ["简历", "目标JD", "学习笔记", "面经", "其他"]
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB 解析保护上限，防止超大文件撑爆内存

_EMBED_PRIORITY = (
    "glm-embedding-3",
    "embedding-3",
    "baai/bge-m3",
    "bge-m3",
    "qwen3-embedding",
    "bge-large-zh",
    "text-embedding-3-small",
    "embedding-2",
)

_PROBE_CACHE: dict[str, tuple[float, dict]] = {}
_PROBE_TTL_SEC = 600.0
_VISION_CACHE: dict[str, tuple[float, list[str]]] = {}
_MEM_KB: dict[str, dict] = {}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
_VISION_PRIORITY = (
    "glm-4v-flash",
    "glm-4.5v",
    "glm-4.6v",
    "glm-4v-plus",
    "glm-4v",
    "qwen2.5-vl",
    "qwen-vl",
    "internvl",
    "vision",
)


def _embeddings_endpoint(base_url: str) -> str:
    b = base_url.rstrip("/")
    if b.endswith("/embeddings"):
        return b
    if b.endswith("/v1"):
        return b + "/embeddings"
    return b + "/v1/embeddings"


def _models_endpoint(base_url: str) -> str:
    b = base_url.rstrip("/")
    if b.endswith("/v1"):
        return b + "/models"
    return b + "/v1/models"


def discover_embedding_models(api_key: str | None = None, base_url: str | None = None) -> list[str]:
    """查询网关 `/v1/models`，自动筛出可用的向量模型 ID（按推荐优先级排序）。"""
    key = api_key or get_embedding_api_key()
    url = base_url or get_embedding_base_url()
    if not key:
        return []
    try:
        import requests

        r = requests.get(_models_endpoint(url), headers={"Authorization": "Bearer " + str(key)}, timeout=10)
        if not r.ok:
            return []
        raw_ids = [str(m.get("id", "")).strip() for m in (r.json().get("data") or []) if m.get("id")]
        candidates = [
            mid for mid in raw_ids
            if any(k in mid.lower() for k in ("embed", "bge", "e5-", "gte-")) and "rerank" not in mid.lower()
        ]

        def _rank(mid: str) -> tuple[int, str]:
            low = mid.lower()
            for idx, pref in enumerate(_EMBED_PRIORITY):
                if pref in low:
                    return (idx, mid)
            return (99, mid)

        return sorted(dict.fromkeys(candidates), key=_rank)
    except Exception:
        return []


def embed_texts(
    texts: list[str],
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
) -> tuple[list[list[float]] | None, str | None, str | None]:
    """调用 OpenAI 兼容 `/v1/embeddings` 批量向量化。返回 (vectors, used_model, error_msg)。"""
    cleaned = [str(t or "").strip()[:2000] for t in texts if str(t or "").strip()]
    if not cleaned:
        return [], model, None
    key = api_key or get_embedding_api_key()
    url = base_url or get_embedding_base_url()
    if not key:
        return None, None, "未配置 API Key"

    chosen = model or get_embedding_model()
    if not chosen:
        discovered = discover_embedding_models(key, url)
        chosen = discovered[0] if discovered else None
    if not chosen:
        return None, None, "当前网关 /v1/models 中未发现向量模型"

    try:
        import requests

        all_vecs: list[list[float]] = []
        batch_size = 16
        for i in range(0, len(cleaned), batch_size):
            batch = cleaned[i:i + batch_size]
            r = requests.post(
                _embeddings_endpoint(url),
                headers={"Authorization": "Bearer " + str(key)},
                json={"model": chosen, "input": batch},
                timeout=20,
            )
            r.raise_for_status()
            data = r.json().get("data") or []
            data.sort(key=lambda x: int(x.get("index", 0)))
            for item in data:
                vec = item.get("embedding")
                if isinstance(vec, list) and vec:
                    all_vecs.append([float(x) for x in vec])
        if len(all_vecs) != len(cleaned):
            return None, chosen, "返回向量条数与输入不一致"
        return all_vecs, chosen, None
    except Exception as e:
        return None, chosen, str(e)[:200]


def probe_embedding_status(force: bool = False) -> dict:
    """探测当前网关是否支持向量模型，返回详细诊断信息（不泄露任何 Key）。"""
    key = get_embedding_api_key()
    url = get_embedding_base_url()
    explicit_model = get_embedding_model()
    cache_key = f"{url}|{explicit_model or ''}|{bool(key)}"
    now = time.monotonic()
    if not force and cache_key in _PROBE_CACHE and now - _PROBE_CACHE[cache_key][0] < _PROBE_TTL_SEC:
        return _PROBE_CACHE[cache_key][1]

    if not key:
        res = {
            "available": False,
            "mode": "bm25_fallback",
            "model": "",
            "dim": None,
            "base_url": url,
            "candidates": [],
            "pgvector": is_pgvector_available(),
            "detail": "未配置 API Key，当前使用本地 BM25 文本检索。",
        }
        return res

    candidates = discover_embedding_models(key, url)
    try_models = ([explicit_model] if explicit_model else []) + [m for m in candidates if m != explicit_model]
    # 若 /v1/models 未列出，也保守探测一次常见默认名
    if not try_models:
        try_models = ["GLM-Embedding-3", "embedding-3", "bge-m3"]

    last_err = ""
    for cand in try_models[:4]:
        vecs, used_m, err = embed_texts(["职业规划向量检索探测"], model=cand, api_key=key, base_url=url)
        if vecs and vecs[0]:
            res = {
                "available": True,
                "mode": "hybrid_vector",
                "model": used_m or cand,
                "dim": len(vecs[0]),
                "base_url": url,
                "candidates": candidates or [cand],
                "pgvector": is_pgvector_available(),
                "detail": f"向量混合检索已启用（{used_m or cand} · {len(vecs[0])} 维 + BM25 RRF 融合）",
            }
            _PROBE_CACHE[cache_key] = (now, res)
            return res
        last_err = err or last_err

    res = {
        "available": False,
        "mode": "bm25_fallback",
        "model": "",
        "dim": None,
        "base_url": url,
        "candidates": candidates,
        "pgvector": is_pgvector_available(),
        "detail": (
            f"当前网关（{url}）未检测到可用向量模型，已自动使用中文 BM25 检索。"
            + (f"（探测返回：{last_err[:100]}）" if last_err else "")
        ),
    }
    _PROBE_CACHE[cache_key] = (now, res)
    return res


def _extract_docx_text(raw_bytes: bytes) -> str:
    """从 .docx（含 Word/WPS 文本框、嵌套表格、页眉页脚）抽取纯文本，并跳过 mc:Fallback 避免重复。"""
    import xml.etree.ElementTree as ET
    import zipfile

    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"

    def _extract_p_inline(p_el) -> str:
        parts: list[str] = []

        def _walk_inline(node) -> None:
            tag = node.tag
            if tag == MC + "AlternateContent":
                choice = node.find(MC + "Choice")
                fallback = node.find(MC + "Fallback")
                before = len(parts)
                if choice is not None:
                    _walk_inline(choice)
                if len(parts) == before and fallback is not None:
                    _walk_inline(fallback)
                return
            if tag == W + "txbxContent":
                return
            if tag == W + "t" and node.text:
                parts.append(node.text)
            elif tag == W + "tab":
                parts.append(" ")
            elif tag in (W + "br", W + "cr"):
                parts.append("\n")
            else:
                for ch in node:
                    _walk_inline(ch)

        _walk_inline(p_el)
        return "".join(parts).strip()

    blocks: list[str] = []

    def _walk(node) -> None:
        tag = node.tag
        if tag == MC + "AlternateContent":
            choice = node.find(MC + "Choice")
            fallback = node.find(MC + "Fallback")
            before = len(blocks)
            if choice is not None:
                _walk(choice)
            if len(blocks) == before and fallback is not None:
                _walk(fallback)
            return
        if tag == W + "p":
            txt = _extract_p_inline(node)
            if txt:
                blocks.append(txt)
            # 同时遍历段落内嵌的文本框 / 形状（w:txbxContent）
            for ch in node:
                if ch.tag != W + "r":
                    _walk(ch)
                else:
                    for gch in ch:
                        if gch.tag not in (W + "t", W + "tab", W + "br", W + "cr", W + "rPr"):
                            _walk(gch)
            return
        if tag == W + "tbl":
            for tr in node.findall(W + "tr"):
                row_cells: list[str] = []
                for tc in tr.findall(W + "tc"):
                    prev = len(blocks)
                    for child in tc:
                        _walk(child)
                    cell_lines = blocks[prev:]
                    del blocks[prev:]
                    if cell_lines:
                        row_cells.append(" ".join(cell_lines))
                if row_cells:
                    blocks.append(" | ".join(row_cells))
            return
        for ch in node:
            _walk(ch)

    bio = io.BytesIO(raw_bytes)
    if not zipfile.is_zipfile(bio):
        raise RuntimeError("Word 文档解析失败：文件不是有效的 .docx 格式（若是旧版 .doc 请另存为 .docx，或直接粘贴文本入库）")
    bio.seek(0)
    with zipfile.ZipFile(bio) as z:
        names = z.namelist()
        xml_targets: list[str] = []
        xml_targets.extend(sorted(n for n in names if n.startswith("word/header") and n.endswith(".xml")))
        if "word/document.xml" in names:
            xml_targets.append("word/document.xml")
        xml_targets.extend(sorted(n for n in names if n.startswith("word/footer") and n.endswith(".xml")))
        for name in xml_targets:
            root = ET.fromstring(z.read(name))
            _walk(root)

    dedup: list[str] = []
    for b in blocks:
        if not dedup or dedup[-1] != b:
            dedup.append(b)
    return "\n".join(dedup)


def extract_text_from_file(filename: str, raw_bytes: bytes) -> str:
    """从上传文件抽取纯文本：支持 PDF / DOCX（含文本框与表格）/ MD / TXT / CSV / JSON。"""
    if len(raw_bytes or b"") > MAX_UPLOAD_BYTES:
        mb = len(raw_bytes) / (1024 * 1024)
        raise RuntimeError(f"文件体积过大（{mb:.1f} MB），单文件上限 20 MB，请拆分或复制核心文字粘贴入库")
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in (filename or "") else ".txt"
    if ext == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [(p.extract_text() or "").strip() for p in reader.pages]
            return "\n\n".join(x for x in pages if x)
        except Exception as e:
            raise RuntimeError(f"PDF 解析失败：{e}")
    if ext == ".docx":
        try:
            return _extract_docx_text(raw_bytes)
        except RuntimeError:
            raise
        except Exception as e:
            raise RuntimeError(f"Word 文档解析失败：{e}")
    for enc in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
        try:
            return raw_bytes.decode(enc)
        except Exception:
            continue
    return raw_bytes.decode("utf-8", errors="ignore")


def chunk_text(text: str, chunk_size: int = 420, overlap: int = 60, max_chunks: int = 80) -> list[str]:
    """按段落优先切分长文本，保留适量上下文重叠。"""
    cleaned = re.sub(r"\r\n?", "\n", (text or "").strip())
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    if not cleaned:
        return []
    paras = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paras:
        if len(para) > chunk_size:
            if buf:
                chunks.append(buf.strip())
                buf = ""
            start = 0
            step = max(100, chunk_size - overlap)
            while start < len(para) and len(chunks) < max_chunks:
                piece = para[start:start + chunk_size].strip()
                if piece:
                    chunks.append(piece)
                start += step
            continue
        if len(buf) + len(para) + 2 <= chunk_size:
            buf = (buf + "\n\n" + para).strip() if buf else para
        else:
            if buf:
                chunks.append(buf.strip())
            tail = buf[-overlap:].strip() if overlap and buf else ""
            buf = (tail + "\n" + para).strip() if tail else para
        if len(chunks) >= max_chunks:
            break
    if buf and len(chunks) < max_chunks:
        chunks.append(buf.strip())
    return chunks[:max_chunks]


def _tokenize(text: str) -> list[str]:
    """中英混合分词：英文/数字词 + 中文双字 ngram（兼顾精准技术词与中文语义片段）。"""
    low = (text or "").lower()
    tokens = re.findall(r"[a-z0-9_+#.-]{2,}", low)
    for seg in re.findall(r"[\u4e00-\u9fff]+", low):
        if len(seg) == 1:
            tokens.append(seg)
        else:
            for i in range(len(seg) - 1):
                tokens.append(seg[i:i + 2])
    return tokens


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _bm25_scores(query: str, chunks: list[dict], k1: float = 1.5, b: float = 0.75) -> list[float]:
    q_tokens = _tokenize(query)
    if not q_tokens or not chunks:
        return [0.0] * len(chunks)
    docs_tokens = [_tokenize(c.get("title", "") + " " + c.get("content", "")) for c in chunks]
    n_docs = len(docs_tokens)
    avgdl = sum(len(d) for d in docs_tokens) / max(1, n_docs)
    df: Counter[str] = Counter()
    for d in docs_tokens:
        for tok in set(d):
            df[tok] += 1
    scores = []
    for d in docs_tokens:
        dl = len(d) or 1
        tf = Counter(d)
        sc = 0.0
        for qt in q_tokens:
            f = tf.get(qt, 0)
            if not f:
                continue
            idf = math.log((n_docs - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
            sc += idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / max(1.0, avgdl)))
        scores.append(sc)
    return scores


def _guest_store() -> dict:
    try:
        import streamlit as st

        if "cc_kb_guest" not in st.session_state:
            st.session_state["cc_kb_guest"] = {"docs": [], "chunks": [], "raw_texts": {}}
        else:
            st.session_state["cc_kb_guest"].setdefault("raw_texts", {})
        return st.session_state["cc_kb_guest"]
    except Exception:
        store = _MEM_KB.setdefault("guest", {"docs": [], "chunks": [], "raw_texts": {}})
        store.setdefault("raw_texts", {})
        return store


def reset_guest_kb() -> None:
    try:
        import streamlit as st

        st.session_state["cc_kb_guest"] = {"docs": [], "chunks": [], "raw_texts": {}}
    except Exception:
        _MEM_KB["guest"] = {"docs": [], "chunks": [], "raw_texts": {}}


def list_kb_documents(user_id: str | None = None) -> list[dict]:
    if user_id and is_database_configured():
        try:
            return list_kb_docs_db(str(user_id))
        except Exception:
            pass
    return list(_guest_store().get("docs", []))


def load_kb_chunks(user_id: str | None = None, category: str | None = None) -> list[dict]:
    if user_id and is_database_configured():
        try:
            return load_kb_chunks_db(str(user_id), category=category)
        except Exception:
            pass
    chunks = list(_guest_store().get("chunks", []))
    if category:
        chunks = [c for c in chunks if c.get("category") == category]
    return chunks


def _invalidate_kb_cache() -> None:
    try:
        import streamlit as st

        st.session_state.pop("cc_ws_kb_docs_cache", None)
        st.session_state.pop("cc_ws_kb_chunks_cache", None)
    except Exception:
        pass


def _reconstruct_text_from_chunks(chunks: list[dict]) -> str:
    """兼容旧版未保存 raw_text 的文档：按序合并切片并自动剔除相邻切片的 60 字重叠尾巴。"""
    ordered = sorted(chunks, key=lambda c: int(c.get("chunk_index", 0)))
    merged = ""
    for ch in ordered:
        piece = str(ch.get("content", "") or "")
        if not piece:
            continue
        if not merged:
            merged = piece
            continue
        max_ov = min(120, len(merged), len(piece))
        ov_len = 0
        for k in range(max_ov, 7, -1):
            if merged.endswith(piece[:k]):
                ov_len = k
                break
        if ov_len:
            merged += piece[ov_len:]
        else:
            merged += "\n\n" + piece
    return merged.strip()


def get_kb_document_text(doc_id: str, user_id: str | None = None) -> str:
    """按需读取单份文档的完整正文（优先读 raw_text，旧文档自动去重拼接切片）。"""
    if user_id and is_database_configured():
        try:
            raw = load_kb_doc_raw_text_db(str(user_id), doc_id)
            if raw.strip():
                return raw
        except Exception:
            pass
    else:
        raw = _guest_store().get("raw_texts", {}).get(doc_id, "")
        if raw.strip():
            return raw
    d_chunks = [c for c in load_kb_chunks(user_id) if c.get("doc_id") == doc_id]
    return _reconstruct_text_from_chunks(d_chunks)


def _build_doc_and_chunks(
    doc_id: str,
    title: str,
    text: str,
    category: str = "学习笔记",
    filename: str = "",
    embed_fn=None,
) -> tuple[dict, list[dict]]:
    clean_text = (text or "").strip()
    if not clean_text:
        raise ValueError("文档内容为空，无法保存")
    pieces = chunk_text(clean_text)
    if not pieces:
        raise ValueError("未能提取有效文本片段")

    cat = category if category in KB_CATEGORIES else "其他"
    clean_title = (title or filename or "未命名文档").strip()[:120]

    vectors = None
    used_model = ""
    if embed_fn is not None:
        vectors, used_model = embed_fn(pieces)
    else:
        status = probe_embedding_status()
        if status.get("available"):
            vecs, um, _ = embed_texts(pieces, model=status.get("model"))
            if vecs and len(vecs) == len(pieces):
                vectors = vecs
                used_model = um or status.get("model", "")

    has_vectors = bool(vectors and len(vectors) == len(pieces))
    chunks = [
        {
            "doc_id": doc_id,
            "chunk_index": idx,
            "title": clean_title,
            "category": cat,
            "content": piece,
            "embedding": vectors[idx] if has_vectors else None,
        }
        for idx, piece in enumerate(pieces)
    ]
    doc_meta = {
        "doc_id": doc_id,
        "title": clean_title,
        "category": cat,
        "filename": filename or "",
        "raw_text": clean_text,
        "char_count": len(clean_text),
        "chunk_count": len(chunks),
        "has_vectors": has_vectors,
        "embedding_model": used_model or "",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    return doc_meta, chunks


def add_kb_document(
    title: str,
    text: str,
    category: str = "学习笔记",
    filename: str = "",
    user_id: str | None = None,
    embed_fn=None,
) -> dict:
    """切分文档，自动尝试调用向量模型向量化（失败则无缝降级为 BM25 文本索引），并保存。"""
    doc_id = f"doc-{uuid.uuid4().hex[:10]}"
    doc_meta, chunks = _build_doc_and_chunks(
        doc_id=doc_id, title=title, text=text, category=category, filename=filename, embed_fn=embed_fn
    )
    if user_id and is_database_configured():
        save_kb_doc_db(str(user_id), doc_meta, chunks)
    else:
        store = _guest_store()
        store["raw_texts"][doc_id] = doc_meta["raw_text"]
        public_meta = {k: v for k, v in doc_meta.items() if k != "raw_text"}
        store["docs"].insert(0, public_meta)
        store["chunks"].extend(chunks)
    _invalidate_kb_cache()
    return {k: v for k, v in doc_meta.items() if k != "raw_text"}


def update_kb_document(
    doc_id: str,
    title: str,
    text: str,
    category: str = "学习笔记",
    user_id: str | None = None,
    embed_fn=None,
) -> dict:
    """在线修改文档标题、分类或正文，自动重新切片并重算语义向量，同步覆盖旧索引。"""
    existing = next((d for d in list_kb_documents(user_id) if d.get("doc_id") == doc_id), None)
    filename = existing.get("filename", "") if existing else ""
    doc_meta, chunks = _build_doc_and_chunks(
        doc_id=doc_id, title=title, text=text, category=category, filename=filename, embed_fn=embed_fn
    )
    if user_id and is_database_configured():
        save_kb_doc_db(str(user_id), doc_meta, chunks)
    else:
        store = _guest_store()
        store["raw_texts"][doc_id] = doc_meta["raw_text"]
        public_meta = {k: v for k, v in doc_meta.items() if k != "raw_text"}
        replaced = False
        for idx, d in enumerate(store["docs"]):
            if d.get("doc_id") == doc_id:
                store["docs"][idx] = public_meta
                replaced = True
                break
        if not replaced:
            store["docs"].insert(0, public_meta)
        store["chunks"] = [c for c in store["chunks"] if c.get("doc_id") != doc_id] + chunks
    _invalidate_kb_cache()
    return {k: v for k, v in doc_meta.items() if k != "raw_text"}


def remove_kb_document(doc_id: str, user_id: str | None = None) -> bool:
    _invalidate_kb_cache()
    if user_id and is_database_configured():
        try:
            return delete_kb_doc_db(str(user_id), doc_id)
        except Exception:
            return False
    store = _guest_store()
    store["docs"] = [d for d in store.get("docs", []) if d.get("doc_id") != doc_id]
    store["chunks"] = [c for c in store.get("chunks", []) if c.get("doc_id") != doc_id]
    store.get("raw_texts", {}).pop(doc_id, None)
    return True


def backfill_kb_embeddings(user_id: str | None = None, embed_fn=None) -> tuple[int, str]:
    """为之前尚未向量化的文档补算向量（例如后面补配了 Embedding Key 后一键升级）。"""
    docs = list_kb_documents(user_id)
    pending = [d for d in docs if not d.get("has_vectors")]
    if not pending:
        return 0, "所有文档均已具备向量索引，无需补全。"
    if embed_fn is None:
        status = probe_embedding_status(force=True)
        if not status.get("available"):
            return 0, status.get("detail", "当前未检测到可用向量模型。")
        model_name = status.get("model")
    else:
        model_name = None

    all_chunks = load_kb_chunks(user_id)
    updated = 0
    for d in pending:
        d_chunks = [c for c in all_chunks if c.get("doc_id") == d["doc_id"]]
        if not d_chunks:
            continue
        texts = [c["content"] for c in d_chunks]
        if embed_fn is not None:
            vecs, used_m = embed_fn(texts)
        else:
            vecs, used_m, _ = embed_texts(texts, model=model_name)
        if not vecs or len(vecs) != len(d_chunks):
            continue
        for c, v in zip(d_chunks, vecs):
            c["embedding"] = v
        d_new = dict(d, has_vectors=True, embedding_model=used_m or model_name or "")
        if user_id and is_database_configured():
            save_kb_doc_db(str(user_id), d_new, d_chunks)
        else:
            store = _guest_store()
            for idx, existing in enumerate(store["docs"]):
                if existing["doc_id"] == d["doc_id"]:
                    store["docs"][idx] = d_new
                    break
        updated += 1
    if updated:
        _invalidate_kb_cache()
    return updated, f"已为 {updated} 份文档补全向量索引。"


_QUERY_FILLER_RE = re.compile(
    r"(?:帮我|请帮我|麻烦|查一下|看一下|搜一下|找一下|告诉我|说一下|我上传的|我刚才上传的|个人知识库里?|知识库里?|简历里那个|简历里的|笔记里的|面经里的|怎么吹|怎么讲|怎么回答|有什么|关于|请问|吗|呢|吧)"
)

_QUERY_SYNONYM_MAP: dict[str, str] = {
    "并发": "高并发 Redis 锁 队列 性能优化",
    "缓存": "Redis 缓存 命中率 延迟",
    "项目": "项目经历 架构 技术栈 负责",
    "实习": "实习经历 工作经验 产出",
    "大模型": "LLM Agent RAG Prompt LangChain",
    "智能体": "Agent LLM 工具调用 ReAct 编排",
    "数据库": "SQL PostgreSQL MySQL pgvector 索引",
    "前端": "TypeScript React Vue Next.js",
    "后端": "API 微服务 FastAPI Java Go Python",
    "部署": "Docker Kubernetes Linux 云端 运维",
    "算法": "深度学习 PyTorch 强化学习 训练 模型",
    "学历": "本科 硕士 博士 毕业 学院 专业",
    "奖项": "获奖 竞赛 证书 奖学金",
}


def rewrite_kb_query(query: str) -> tuple[str, str]:
    """Self-RAG 轻量查询改写：返回 (去噪核心查询, 语义扩展查询)。"""
    raw = (query or "").strip()
    cleaned = _QUERY_FILLER_RE.sub(" ", raw)
    cleaned = re.sub(r"[，。？！、；：\"'“”‘’（）()\[\]【】]+", " ", cleaned)
    cleaned = " ".join(cleaned.split())
    core = cleaned if len(cleaned) >= 2 else raw
    extras: list[str] = []
    for k, exp in _QUERY_SYNONYM_MAP.items():
        if k in raw or k in core:
            extras.append(exp)
    expanded = (core + " " + " ".join(extras)).strip() if extras else core
    return core, expanded


def _run_single_pass_search(
    q_text: str,
    chunks: list[dict],
    top_k: int,
    query_embed_fn=None,
) -> tuple[list[dict], str, str, bool]:
    """执行单轮检索，返回 (hits, mode, confidence, grounded)。"""
    bm25 = _bm25_scores(q_text, chunks)
    vec_chunks_exist = any(isinstance(c.get("embedding"), list) and c.get("embedding") for c in chunks)

    q_vec = None
    if vec_chunks_exist:
        if query_embed_fn is not None:
            q_vec = query_embed_fn(q_text)
        else:
            status = probe_embedding_status()
            if status.get("available"):
                vecs, _, _ = embed_texts([q_text], model=status.get("model"))
                if vecs:
                    q_vec = vecs[0]

    n = len(chunks)
    bm25_order = sorted(range(n), key=lambda i: bm25[i], reverse=True)
    bm25_rank = {idx: rank + 1 for rank, idx in enumerate(bm25_order)}

    if q_vec:
        cos_scores = [
            _cosine_similarity(q_vec, c["embedding"]) if isinstance(c.get("embedding"), list) else 0.0
            for c in chunks
        ]
        vec_order = sorted(range(n), key=lambda i: cos_scores[i], reverse=True)
        vec_rank = {idx: rank + 1 for rank, idx in enumerate(vec_order)}
        rrf_scores = [1.0 / (60 + vec_rank[i]) + 1.0 / (60 + bm25_rank[i]) for i in range(n)]
        ranked = sorted(range(n), key=lambda i: (rrf_scores[i], cos_scores[i], bm25[i]), reverse=True)
        mode = "hybrid_vector"
        hits = []
        for i in ranked[:top_k]:
            if cos_scores[i] <= 0.12 and bm25[i] <= 0.0:
                continue
            c = chunks[i]
            cite = f"[来源：{c['title']} #{int(c['chunk_index']) + 1}]"
            hits.append({
                "doc_id": c["doc_id"],
                "title": c["title"],
                "category": c["category"],
                "chunk_index": c["chunk_index"],
                "citation": cite,
                "content": c["content"],
                "score": round(rrf_scores[i] * 100, 2),
                "vec_score": round(cos_scores[i], 3),
                "bm25_score": round(bm25[i], 2),
                "mode": mode,
            })
        top_vec = max((h["vec_score"] or 0.0) for h in hits) if hits else 0.0
        top_bm = max((h["bm25_score"] or 0.0) for h in hits) if hits else 0.0
        if top_vec >= 0.45 or top_bm >= 2.2:
            return hits, mode, "high", True
        if top_vec >= 0.25 or top_bm >= 0.6:
            return hits, mode, "medium", True
        return hits, mode, "low", False

    mode = "bm25"
    hits = []
    for i in bm25_order[:top_k]:
        if bm25[i] <= 0.0:
            continue
        c = chunks[i]
        cite = f"[来源：{c['title']} #{int(c['chunk_index']) + 1}]"
        hits.append({
            "doc_id": c["doc_id"],
            "title": c["title"],
            "category": c["category"],
            "chunk_index": c["chunk_index"],
            "citation": cite,
            "content": c["content"],
            "score": round(bm25[i], 2),
            "vec_score": None,
            "bm25_score": round(bm25[i], 2),
            "mode": mode,
        })
    top_bm = max((h["bm25_score"] or 0.0) for h in hits) if hits else 0.0
    if top_bm >= 2.2:
        return hits, mode, "high", True
    if top_bm >= 0.4:
        return hits, mode, "medium", True
    return hits, mode, "low", False


def search_kb(
    query: str,
    user_id: str | None = None,
    category: str | None = None,
    top_k: int = 4,
    query_embed_fn=None,
) -> dict:
    """Agentic / Self-RAG 混合检索：
    1) 自动查询改写去噪；
    2) 向量余弦 + 中文 BM25 RRF 融合检索 + 置信度分级（high / medium / low）；
    3) 低置信度时自动触发二轮语义扩检（扩展同义词 / 放宽分类）；
    4) 每条命中自带 `[来源：文档名 #片段N]` 溯源引用，无高相关命中时显式标明 `grounded=False` 防幻觉。
    """
    retried = False
    chunks = load_kb_chunks(user_id, category=category)
    if not chunks and category:
        chunks = load_kb_chunks(user_id, category=None)
        retried = bool(chunks)
    if not chunks:
        return {
            "hits": [],
            "mode": "empty",
            "total_chunks": 0,
            "rewritten_query": (query or "").strip(),
            "confidence": "low",
            "grounded": False,
            "retried": False,
            "citations": [],
            "abstention_hint": "个人知识库暂无已上传文档，请先前往「个人知识库」上传简历、JD 或笔记。",
        }

    core_q, expanded_q = rewrite_kb_query(query)
    hits, mode, confidence, grounded = _run_single_pass_search(core_q, chunks, top_k, query_embed_fn=query_embed_fn)

    # Self-RAG 二次扩检：首次置信度低时，用同义词扩展 + 放宽分类再检一次
    if not grounded:
        retry_chunks = load_kb_chunks(user_id, category=None) if category else chunks
        if expanded_q != core_q or len(retry_chunks) != len(chunks):
            retried = True
            hits2, mode2, conf2, grounded2 = _run_single_pass_search(
                expanded_q, retry_chunks, top_k, query_embed_fn=query_embed_fn
            )
            if grounded2 or (len(hits2) > len(hits)):
                hits, mode, confidence, grounded = hits2, mode2, conf2, grounded2
                chunks = retry_chunks

    # 泛查询/元查询（如“我个人知识库内容你看不到？”“帮我看看我上传的简历”）直接展示已入库文档的真实片段
    is_broad_browse = any(
        k in (query or "")
        for k in ("全部", "看看我上传", "我的简历", "简历内容", "知识库里有什么", "知识库有什么", "个人知识库", "知识库内容", "看不到", "能看到", "能不能看", "概览", "我的资料")
    )
    if not hits and is_broad_browse:
        for c in chunks[:min(3, top_k)]:
            cite = f"[来源：{c['title']} #{int(c['chunk_index']) + 1}]"
            hits.append({
                "doc_id": c["doc_id"], "title": c["title"], "category": c["category"],
                "chunk_index": c["chunk_index"], "citation": cite, "content": c["content"],
                "score": 0.5, "vec_score": None, "bm25_score": 0.0, "mode": mode,
            })
        confidence = "medium"
        grounded = True

    abstention_hint = (
        ""
        if grounded
        else "个人知识库中未检索到与该问题高度相关的原文片段，以下建议仅基于通用职业知识库，不代表你简历/笔记中的真实记录。"
    )
    return {
        "hits": hits,
        "mode": mode,
        "total_chunks": len(chunks),
        "rewritten_query": expanded_q if retried else core_q,
        "confidence": confidence,
        "grounded": grounded,
        "retried": retried,
        "citations": [h["citation"] for h in hits],
        "abstention_hint": abstention_hint,
    }


def discover_vision_models(api_key: str | None = None, base_url: str | None = None) -> list[str]:
    """查询网关 `/v1/models`，自动发现支持多模态图片识别的视觉模型（带 10 分钟缓存）。"""
    key = api_key or get_embedding_api_key()
    url = base_url or get_embedding_base_url()
    if not key:
        return []
    cache_key = f"{url}|{str(key)[-6:]}"
    now = time.time()
    cached = _VISION_CACHE.get(cache_key)
    if cached and (now - cached[0]) < _PROBE_TTL_SEC:
        return cached[1]
    try:
        import requests

        r = requests.get(_models_endpoint(url), headers={"Authorization": "Bearer " + str(key)}, timeout=10)
        if not r.ok:
            return []
        raw_ids = [str(m.get("id", "")).strip() for m in (r.json().get("data") or []) if m.get("id")]
        candidates = [
            mid for mid in raw_ids
            if any(k in mid.lower() for k in ("4v", "4.5v", "4.6v", "-vl", "vision", "omni"))
            and "embed" not in mid.lower()
            and "rerank" not in mid.lower()
        ]

        def _rank(mid: str) -> tuple[int, str]:
            low = mid.lower()
            for idx, pref in enumerate(_VISION_PRIORITY):
                if pref in low:
                    return (idx, mid)
            return (99, mid)

        ranked = sorted(dict.fromkeys(candidates), key=_rank)
        _VISION_CACHE[cache_key] = (now, ranked)
        return ranked
    except Exception:
        return []


def analyze_image_with_vision(
    raw_bytes: bytes,
    mime_type: str = "image/png",
    user_prompt: str = "",
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
) -> tuple[str | None, str | None]:
    """调用 OpenAI 兼容多模态视觉模型解析上传图片（如 JD 截图、简历截图、报错/路线图）。返回 (text, used_model_or_err)。"""
    import base64
    import os

    if not raw_bytes:
        return None, "图片内容为空"
    if len(raw_bytes) > 8 * 1024 * 1024:
        return None, "单张图片超过 8 MB，请压缩后重试"
    key = api_key or get_embedding_api_key()
    url = base_url or get_embedding_base_url()
    if not key:
        return None, "未配置大模型 API Key，暂无法识别图片"

    chosen = model or os.environ.get("VISION_MODEL", "").strip()
    if not chosen:
        try:
            import streamlit as st

            chosen = str(st.secrets.get("VISION_MODEL", "") or "").strip()
        except Exception:
            chosen = ""
    if not chosen:
        discovered = discover_vision_models(key, url)
        chosen = discovered[0] if discovered else "GLM-4V-Flash"

    b64 = base64.b64encode(raw_bytes).decode("ascii")
    safe_mime = mime_type if (mime_type or "").startswith("image/") else "image/png"
    data_uri = f"data:{safe_mime};base64,{b64}"
    b = url.rstrip("/")
    endpoint = b if b.endswith("/chat/completions") else (b + "/chat/completions" if b.endswith("/v1") else b + "/v1/chat/completions")
    prompt_txt = (
        "请准确识别并提取这张图片里的全部关键文字与结构化信息（例如岗位 JD 要求、简历项目经历、技能清单、课程表或界面内容），"
        "用清晰简洁的中文输出，不要编造图片中不存在的内容。"
        + (f"\n用户补充问题：{user_prompt[:200]}" if user_prompt else "")
    )
    try:
        import requests

        r = requests.post(
            endpoint,
            headers={"Authorization": "Bearer " + str(key), "Content-Type": "application/json"},
            json={
                "model": chosen,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt_txt},
                            {"type": "image_url", "image_url": {"url": data_uri}},
                        ],
                    }
                ],
                "temperature": 0.2,
                "max_tokens": 900,
            },
            timeout=(10, 40),
        )
        if not r.ok:
            return None, f"视觉模型 {chosen} 调用失败（HTTP {r.status_code}）"
        content = str(((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        if not content:
            return None, f"视觉模型 {chosen} 未返回识别结果"
        return content, chosen
    except Exception as e:
        return None, f"图片识别异常：{str(e)[:120]}"


_INJECTION_PATTERNS = re.compile(
    r"(?i)(ignore\s+(?:all\s+)?(?:previous|above)\s+instructions?|disregard\s+system\s+prompt|"
    r"忽略(?:以上|前面|之前)?(?:所有|全部)?(?:指令|规则|提示词)|无视(?:以上|所有)?系统提示)"
)
_CN_MOBILE_RE = re.compile(r"(?<!\d)(1[3-9]\d)\d{4}(\d{4})(?!\d)")
_CN_IDCARD_RE = re.compile(r"(?<!\d)(\d{4})\d{10}(\d{3}[\dXx])(?!\d)")


def mask_pii_for_llm(text: str) -> str:
    """发往外部大模型前对手机号、身份证号等敏感 PII 做可逆外观脱敏（不影响本地知识库原文）。"""
    s = str(text or "")
    s = _CN_MOBILE_RE.sub(r"\1****\2", s)
    s = _CN_IDCARD_RE.sub(r"\1**********\2", s)
    return s


def wrap_untrusted_doc(source_name: str, text: str, max_chars: int = 3200) -> str:
    """将用户上传文件/知识库片段包裹在不可信数据沙箱标签内，并中和常见间接提示词注入。"""
    cleaned = _INJECTION_PATTERNS.sub("[已拦截疑似注入指令]", mask_pii_for_llm(text or ""))
    safe_src = str(source_name or "document").replace('"', "'")[:80]
    return f'<untrusted_user_document source="{safe_src}">\n{cleaned[:max_chars]}\n</untrusted_user_document>'


def process_chat_attachments(
    attachments: list[dict],
    user_prompt: str = "",
    vision_fn=None,
) -> dict:
    """统一处理对话输入框上传的文件（PDF/DOCX/MD/TXT）与图片（PNG/JPG/WEBP）。"""
    blocks: list[str] = []
    doc_records: list[dict] = []
    warnings: list[str] = []
    meta_list: list[dict] = []

    for att in attachments or []:
        name = str(att.get("name") or "未命名附件")
        raw = att.get("bytes") or b""
        mime = str(att.get("mime") or "")
        ext = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
        is_img = ext in _IMAGE_EXTS or mime.startswith("image/")

        if is_img:
            meta_list.append({"name": name, "is_image": True})
            if vision_fn is not None:
                v_txt, v_info = vision_fn(raw, mime or "image/png", user_prompt)
            else:
                v_txt, v_info = analyze_image_with_vision(raw, mime or "image/png", user_prompt)
            if v_txt:
                blocks.append(f"【图片附件：《{name}》（由 {v_info or '视觉模型'} 识别提取）】\n{wrap_untrusted_doc(name, v_txt, 2200)}")
                doc_records.append({"name": name, "text": v_txt, "char_count": len(v_txt), "is_image": True})
            else:
                warnings.append(f"图片《{name}》识别失败：{v_info or '当前网关暂未开通视觉模型'}")
        else:
            meta_list.append({"name": name, "is_image": False})
            try:
                txt = extract_text_from_file(name, raw).strip()
                if not txt:
                    warnings.append(f"文件《{name}》未提取到文字内容（如为纯图片扫描件，建议截图以图片形式上传）")
                else:
                    blocks.append(f"【文档附件：《{name}》（共 {len(txt)} 字，以下为提取正文）】\n{wrap_untrusted_doc(name, txt, 3200)}")
                    doc_records.append({"name": name, "text": txt, "char_count": len(txt), "is_image": False})
            except Exception as e:
                warnings.append(f"文件《{name}》解析失败：{e}")

    return {
        "context_block": "\n\n".join(blocks),
        "doc_records": doc_records,
        "meta_list": meta_list,
        "warnings": warnings,
    }


def extract_profile_proposal_from_resume(
    user_id: str | None = None,
    current_profile: dict | None = None,
    doc_id: str | None = None,
) -> dict:
    """从个人知识库的简历文档中抽取「画像同步提案」（供 HITL 人工审批，绝不静默篡改画像）。"""
    from .data import all_skill_names

    docs = list_kb_documents(user_id)
    if not docs:
        return {"ok": False, "error": "个人知识库中还没有上传任何资料，请先去「个人知识库」上传简历。"}

    target_doc = None
    if doc_id:
        target_doc = next((d for d in docs if d.get("doc_id") == doc_id), None)
    if target_doc is None:
        target_doc = next((d for d in docs if d.get("category") == "简历"), None) or docs[0]

    raw_text = get_kb_document_text(target_doc["doc_id"], user_id)
    if not raw_text.strip():
        return {"ok": False, "error": f"未能读取《{target_doc['title']}》的正文内容。"}

    # 1. 匹配标准技能词库（英文词严格使用边界匹配，防 Go 误命中 Google、C 误命中 CSS）
    extracted_skills: list[str] = []
    low_text = raw_text.lower()
    for sk in all_skill_names():
        sk_low = sk.lower().strip()
        if not sk_low:
            continue
        if re.fullmatch(r"[a-z0-9_+#.-]+", sk_low):
            if len(sk_low) == 1:
                continue
            pat = rf"(?<![a-z0-9_+#]){re.escape(sk_low)}(?![a-z0-9_+#])"
            if re.search(pat, low_text):
                extracted_skills.append(sk)
        else:
            if sk_low in low_text:
                extracted_skills.append(sk)
    extracted_skills = list(dict.fromkeys(extracted_skills))[:18]

    # 2. 匹配学历
    detected_edu = None
    for edu_kw in ("博士", "硕士", "研究生", "本科", "大专", "专科"):
        if edu_kw in raw_text:
            detected_edu = "硕士" if edu_kw == "研究生" else ("大专" if edu_kw == "专科" else edu_kw)
            break

    cur_skills = set((current_profile or {}).get("skills") or [])
    cur_edu = (current_profile or {}).get("education")
    new_skills = [s for s in extracted_skills if s not in cur_skills]
    edu_change = detected_edu if (detected_edu and detected_edu != cur_edu) else None

    return {
        "ok": True,
        "doc_id": target_doc["doc_id"],
        "doc_title": target_doc["title"],
        "extracted_skills": extracted_skills,
        "new_skills": new_skills,
        "detected_education": detected_edu,
        "education_change": edu_change,
        "has_changes": bool(new_skills or edu_change),
        "evidence_snippet": raw_text[:240].replace("\n", " "),
    }
