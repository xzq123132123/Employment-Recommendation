# -*- coding: utf-8 -*-
"""个人知识库：上传个人简历、目标岗位 JD、学习笔记与面经，供智能体自动语义检索与面试联动。"""
from __future__ import annotations

import html
import importlib

import streamlit as st

import compass.database as _cc_db
import compass.knowledge_base as _cc_kb
from compass.auth import logout

# 兼容 Streamlit Cloud 热更新：新推送在 compass.database / knowledge_base 新增函数时自动重载旧模块
if not hasattr(_cc_db, "load_kb_doc_raw_text_db"):
    importlib.reload(_cc_db)
if not hasattr(_cc_kb, "update_kb_document") or not hasattr(_cc_kb, "extract_profile_proposal_from_resume"):
    importlib.reload(_cc_kb)

is_database_configured = _cc_db.is_database_configured
KB_CATEGORIES = _cc_kb.KB_CATEGORIES
add_kb_document = _cc_kb.add_kb_document
backfill_kb_embeddings = _cc_kb.backfill_kb_embeddings
extract_profile_proposal_from_resume = _cc_kb.extract_profile_proposal_from_resume
extract_text_from_file = _cc_kb.extract_text_from_file
get_kb_document_text = _cc_kb.get_kb_document_text
list_kb_documents = _cc_kb.list_kb_documents
load_kb_chunks = _cc_kb.load_kb_chunks
remove_kb_document = _cc_kb.remove_kb_document
update_kb_document = _cc_kb.update_kb_document
from compass.state import get_profile, save_profile
from compass.ui import compact_header, page_setup, sidebar_profile

page_setup("个人知识库", "🗂️")
sidebar_profile()

compact_header(
    "CAREER COMPASS · 个人求职知识库",
    "个人知识库",
    "上传你的个人简历、目标岗位 JD、学习笔记与面经；智能体在模拟面试、STAR 简历改写、JD 缺口对比与学习答疑时会自动检索引用。",
    ["📄 支持 PDF / Word / MD / TXT", "✨ 智能语义检索联动", "🔒 仅本人账号可见"],
)

user_id = st.session_state.get("cc_user_id")
if not user_id:
    st.info(
        "🔒 **个人求职知识库仅对登录账号开放**\n\n"
        "登录或注册账号后，你可以上传自己的简历、目标岗位 JD、学习笔记与面经：\n"
        "- 🎤 模拟面试官会自动结合你简历上的真实项目出深挖题；\n"
        "- 📋 JD 缺口诊断会自动对照你真实简历中的技能；\n"
        "- 📝 STAR 简历改写可直接读取你上传的简历原文逐条优化。"
    )
    if st.button("🔑 立即登录 / 注册解锁个人知识库", type="primary", key="kb_page_login_btn"):
        logout()
        st.rerun()
    st.stop()

can_persist = bool(user_id and is_database_configured())
kb_uid = str(user_id) if can_persist else None


def _get_docs_cached() -> list[dict]:
    cached = st.session_state.get("cc_ws_kb_docs_cache")
    if cached is not None and cached.get("uid") == kb_uid:
        return cached["docs"]
    docs = list_kb_documents(kb_uid)
    st.session_state["cc_ws_kb_docs_cache"] = {"uid": kb_uid, "docs": docs}
    return docs


def _get_chunks_cached() -> list[dict]:
    cached = st.session_state.get("cc_ws_kb_chunks_cache")
    if cached is not None and cached.get("uid") == kb_uid:
        return cached["chunks"]
    chunks = load_kb_chunks(kb_uid)
    st.session_state["cc_ws_kb_chunks_cache"] = {"uid": kb_uid, "chunks": chunks}
    return chunks


docs = _get_docs_cached()
total_chunks = sum(int(d.get("chunk_count", 0) or 0) for d in docs)
total_chars = sum(int(d.get("char_count", 0) or 0) for d in docs)
pending_vec = sum(1 for d in docs if not d.get("has_vectors"))

m1, m2, m3 = st.columns(3)
m1.metric("已入库资料", f"{len(docs)} 份")
m2.metric("知识切片", f"{total_chunks} 段")
m3.metric("总字数", f"{total_chars:,} 字")

left_col, right_col = st.columns([1.05, 1.45], gap="large")

with left_col:
    st.markdown("### ➕ 添加个人资料")
    with st.container(border=True):
        cat = st.selectbox("资料分类", KB_CATEGORIES, index=0, key="kb_page_cat")
        if "kb_page_add_mode" not in st.session_state:
            st.session_state["kb_page_add_mode"] = "📁 上传文件"
        add_mode = st.segmented_control(
            "添加方式",
            options=["📁 上传文件", "✍️ 粘贴文本"],
            required=True,
            label_visibility="collapsed",
            key="kb_page_add_mode",
        ) or "📁 上传文件"

        if add_mode == "📁 上传文件":
            up_file = st.file_uploader(
                "选择文件（PDF / Word .docx / Markdown / TXT，上限 20 MB）",
                type=["pdf", "docx", "md", "txt"],
                key="kb_page_uploader",
            )
            custom_title = st.text_input("文档标题（可选，默认用文件名）", placeholder="例如：2026 校招后端简历", key="kb_page_file_title")
            if st.button("📥 解析并加入知识库", type="primary", width="stretch", disabled=(up_file is None), key="kb_page_upload_btn"):
                try:
                    with st.spinner("正在解析文档并建立语义索引…"):
                        raw_txt = extract_text_from_file(up_file.name, up_file.getvalue())
                        doc = add_kb_document(
                            custom_title.strip() or up_file.name.rsplit(".", 1)[0],
                            raw_txt,
                            category=cat,
                            filename=up_file.name,
                            user_id=kb_uid,
                        )
                    st.success(f"✅ 已入库《{doc['title']}》（{doc['chunk_count']} 段切片）")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
        else:
            p_title = st.text_input("资料标题", placeholder="例如：字节后端实习 JD / Redis 复盘笔记", key="kb_page_paste_title")
            p_body = st.text_area("正文内容", height=220, placeholder="粘贴你的简历正文、岗位 JD、学习笔记或面经…", key="kb_page_paste_body")
            if st.button("💾 保存到知识库", type="primary", width="stretch", key="kb_page_paste_btn"):
                if not p_body.strip():
                    st.warning("请先输入或粘贴正文内容。")
                else:
                    with st.spinner("正在切片并建立语义索引…"):
                        doc = add_kb_document(p_title.strip() or f"{cat}资料", p_body, category=cat, user_id=kb_uid)
                    st.success(f"✅ 已入库《{doc['title']}》（{doc['chunk_count']} 段切片）")
                    st.rerun()

    if pending_vec:
        if st.button(f"✨ 为 {pending_vec} 份旧资料升级语义索引", width="stretch", key="kb_page_backfill_btn"):
            with st.spinner("正在补全语义索引…"):
                _, bf_msg = backfill_kb_embeddings(kb_uid)
            st.toast(bf_msg)
            st.rerun()

    st.page_link("pages/10_AI学习顾问.py", label="✨ 去 AI 智能体工作台使用这些资料 →", width="stretch")

with right_col:
    st.markdown("### 📂 我的资料库")
    if "kb_page_filter_cat" not in st.session_state:
        st.session_state["kb_page_filter_cat"] = "全部"
    filter_cat = st.segmented_control(
        "按分类筛选",
        options=["全部", *KB_CATEGORIES],
        required=True,
        label_visibility="collapsed",
        key="kb_page_filter_cat",
    ) or "全部"

    shown_docs = docs if filter_cat == "全部" else [d for d in docs if d.get("category") == filter_cat]
    chunks_by_doc: dict[str, list[dict]] = {}
    if shown_docs:
        for ch in _get_chunks_cached():
            chunks_by_doc.setdefault(str(ch.get("doc_id", "")), []).append(ch)
    editing_doc_id = st.session_state.get("kb_editing_doc_id")
    if not shown_docs:
        st.info("该分类下还没有资料。在左侧上传你的简历、目标 JD 或学习笔记后，智能体就能自动调用了。")
    else:
        for d in shown_docs:
            did = str(d["doc_id"])
            is_editing = (editing_doc_id == did)
            with st.container(border=True):
                c1, c_edit, c_del = st.columns([3.4, 0.9, 0.9])
                with c1:
                    st.markdown(
                        f'<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">'
                        f'<span class="cc-pill">{html.escape(str(d.get("category", "")))}</span>'
                        f'<b style="font-size:1.02rem;color:#0f172a">{html.escape(str(d.get("title", "")))}</b></div>',
                        unsafe_allow_html=True,
                    )
                    meta_parts = [f"{d.get('chunk_count', 0)} 段切片", f"{d.get('char_count', 0):,} 字"]
                    if d.get("created_at"):
                        meta_parts.append(str(d["created_at"]))
                    st.caption(" · ".join(meta_parts))
                def _close_editor(doc_id_to_close: str) -> None:
                    st.session_state.pop("kb_editing_doc_id", None)
                    for _k in ("kb_edit_loaded_", "kb_ed_title_", "kb_ed_cat_", "kb_ed_body_"):
                        st.session_state.pop(f"{_k}{doc_id_to_close}", None)

                with c_edit:
                    if st.button("收起" if is_editing else "✏️ 修改", key=f"kb_page_edit_{did}", width="stretch"):
                        if is_editing:
                            _close_editor(did)
                        else:
                            if editing_doc_id and editing_doc_id != did:
                                _close_editor(str(editing_doc_id))
                            st.session_state["kb_editing_doc_id"] = did
                            st.session_state[f"kb_edit_loaded_{did}"] = get_kb_document_text(did, kb_uid)
                        st.rerun()
                with c_del:
                    if st.button("🗑️ 删除", key=f"kb_page_del_{did}", width="stretch"):
                        if is_editing:
                            _close_editor(did)
                        remove_kb_document(did, kb_uid)
                        st.toast(f"已删除《{d['title']}》")
                        st.rerun()

                if is_editing:
                    st.markdown("---")
                    cur_cat = d.get("category", KB_CATEGORIES[0])
                    cat_idx = KB_CATEGORIES.index(cur_cat) if cur_cat in KB_CATEGORIES else 0
                    ec1, ec2 = st.columns([2.2, 1.2])
                    with ec1:
                        ed_title = st.text_input("文档标题", value=str(d.get("title", "")), key=f"kb_ed_title_{did}")
                    with ec2:
                        ed_cat = st.selectbox("资料分类", KB_CATEGORIES, index=cat_idx, key=f"kb_ed_cat_{did}")
                    init_body = st.session_state.get(f"kb_edit_loaded_{did}")
                    if init_body is None:
                        init_body = get_kb_document_text(did, kb_uid)
                        st.session_state[f"kb_edit_loaded_{did}"] = init_body
                    ed_body = st.text_area(
                        "正文内容（保存后自动重新切片并更新语义向量索引）",
                        value=init_body,
                        height=300,
                        key=f"kb_ed_body_{did}",
                    )
                    sb1, sb2 = st.columns([1.6, 1])
                    with sb1:
                        if st.button("💾 保存并更新索引", type="primary", key=f"kb_ed_save_{did}", width="stretch"):
                            if not ed_body.strip():
                                st.warning("正文内容不能为空。")
                            else:
                                with st.spinner("正在重新切片并更新语义索引…"):
                                    updated_doc = update_kb_document(
                                        doc_id=did,
                                        title=ed_title.strip() or str(d.get("title", "未命名文档")),
                                        text=ed_body,
                                        category=ed_cat,
                                        user_id=kb_uid,
                                    )
                                _close_editor(did)
                                st.toast(f"✅ 已保存《{updated_doc['title']}》（{updated_doc['chunk_count']} 段切片）")
                                st.rerun()
                    with sb2:
                        if st.button("取消", key=f"kb_ed_cancel_{did}", width="stretch"):
                            _close_editor(did)
                            st.rerun()

                with st.expander("👀 预览文档切片", expanded=False):
                    d_chunks = chunks_by_doc.get(did, [])
                    for ch in d_chunks[:5]:
                        st.caption(f"片段 #{ch['chunk_index'] + 1}")
                        st.write(ch["content"])
                    if len(d_chunks) > 5:
                        st.caption(f"共 {len(d_chunks)} 段切片，仅预览前 5 段。")

                if d.get("category") == "简历":
                    sync_open = (st.session_state.get("kb_sync_doc_id") == did)
                    if st.button("🤝 从这份简历提取技能，审批同步到个人画像（HITL）", key=f"kb_sync_btn_{did}", width="stretch"):
                        st.session_state["kb_sync_doc_id"] = None if sync_open else did
                        st.rerun()
                    if sync_open:
                        _cur_p = get_profile()
                        _prop = extract_profile_proposal_from_resume(kb_uid, _cur_p, doc_id=did)
                        if not _prop.get("ok"):
                            st.warning(_prop.get("error", "无法提取内容"))
                        elif not _prop.get("has_changes"):
                            st.success("✅ 这份简历识别到的技能与学历已全部同步在你的个人画像中。")
                        else:
                            _ns = _prop.get("new_skills") or []
                            _ec = _prop.get("education_change")
                            if _ns:
                                st.markdown("**拟新增技能：** " + "、".join(f"`{s}`" for s in _ns))
                            if _ec:
                                st.markdown(f"**拟更新学历：** {_cur_p.get('education', '')} → **{_ec}**")
                            sc1, sc2 = st.columns(2)
                            with sc1:
                                if st.button("✅ 批准执行并同步画像", type="primary", key=f"kb_sync_ok_{did}", width="stretch"):
                                    newp = dict(_cur_p)
                                    if _ns:
                                        newp["skills"] = list(dict.fromkeys([*(newp.get("skills") or []), *_ns]))
                                    if _ec:
                                        newp["education"] = _ec
                                    save_profile(newp)
                                    st.session_state["cc_flow_profile_saved"] = True
                                    st.session_state.pop("kb_sync_doc_id", None)
                                    st.toast(f"✅ 已批准同步 {len(_ns)} 项技能到个人画像！")
                                    st.rerun()
                            with sc2:
                                if st.button("取消", key=f"kb_sync_cancel_{did}", width="stretch"):
                                    st.session_state.pop("kb_sync_doc_id", None)
                                    st.rerun()
