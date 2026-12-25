# -*- coding: utf-8 -*-
"""Career Compass 共用 UI 小工具。"""
from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

from .engine import profile_completeness, summary_line
from .auth import logout
from .state import DEFAULT_PROFILE, get_profile

_ROOT = Path(__file__).resolve().parent.parent
_CSS_TEXT: str | None = None

_SCROLL_TOP_JS = """
<script>
(function () {
  try {
    var p = window.parent;
    var path = p.location.pathname;
    if (p.__ccLastPath !== path) {
      p.__ccLastPath = path;
      p.scrollTo(0, 0);
      p.document.documentElement.scrollTop = 0;
      p.document.body.scrollTop = 0;
      var nodes = p.document.querySelectorAll('*');
      for (var i = 0; i < nodes.length; i++) {
        try { if (nodes[i].scrollTop) nodes[i].scrollTop = 0; } catch (e) {}
      }
    }
  } catch (e) {}
})();
</script>
"""


def _reset_scroll_on_nav() -> None:
    """Streamlit 切换页面会保留上一页的滚动位置；路由变化时把主区和侧栏滚回顶部。"""
    try:
        import streamlit.components.v1 as components

        components.html(_SCROLL_TOP_JS, height=0, width=0)
    except Exception:
        pass


def inject_css() -> None:
    global _CSS_TEXT
    # app.py 和每个页面都会调用 —— 每会话只注入一次，别把 35KB CSS 重复塞进每次 rerun。
    if not st.session_state.get("_cc_css_injected"):
        css_file = _ROOT / "assets" / "style.css"
        if css_file.exists():
            if _CSS_TEXT is None:
                _CSS_TEXT = css_file.read_text(encoding="utf-8")
            st.markdown(f"<style>{_CSS_TEXT}</style>", unsafe_allow_html=True)
        st.session_state["_cc_css_injected"] = True
    _reset_scroll_on_nav()


def page_setup(title: str, icon: str) -> None:
    st.set_page_config(page_title=f"{title} · Career Compass", page_icon=icon, layout="wide", initial_sidebar_state="expanded")
    inject_css()


def sidebar_brand() -> None:
    """侧边栏最上方的品牌区。"""
    st.sidebar.markdown(
        '<div class="cc-sidebar-brand"><span class="cc-sidebar-logo">🧭</span>'
        '<span><span class="cc-sidebar-title">Career Compass</span>'
        '<span class="cc-sidebar-sub">专业就业与学习路线 AI</span></span></div>',
        unsafe_allow_html=True,
    )


def hero(eyebrow: str, title: str, subtitle: str, chips: list[str] | None = None) -> None:
    chips_html = "".join(f'<span class="cc-chip">{html.escape(c)}</span>' for c in (chips or []))
    st.markdown(
        f"""
        <div class="cc-hero">
            <div class="cc-eyebrow">{html.escape(eyebrow)}</div>
            <h1>{html.escape(title)}</h1>
            <p>{html.escape(subtitle)}</p>
            <div class="cc-chip-row">{chips_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def sidebar_profile() -> None:
    """在侧边栏显示当前画像的缩影。"""
    if st.session_state.get("cc_is_admin"):
        uname = html.escape(str(st.session_state.get("cc_username", "admin")))
        st.sidebar.markdown(f'<div class="cc-side-user">🛡️ 管理员 · {uname}</div>', unsafe_allow_html=True)
        st.sidebar.page_link("pages/12_管理员后台.py", label="管理员后台", icon="🛡️")
        if st.sidebar.button("🚪 退出登录", key="cc_logout_btn", width="stretch"):
            logout()
            st.rerun()
        return

    p = get_profile()
    pct = profile_completeness(p)
    sample_badge = ' <span class="cc-pill">示例画像</span>' if p == DEFAULT_PROFILE else ""
    sample_hint = '<div class="cc-side-sample">首次访问：点下方「修改我的画像」换成你的信息</div>' if p == DEFAULT_PROFILE else ""
    if st.session_state.get("cc_username"):
        user_line = f'<div class="cc-side-user">👤 {html.escape(str(st.session_state["cc_username"]))} · 已登录</div>'
    elif st.session_state.get("cc_guest_mode"):
        user_line = '<div class="cc-side-user">👤 游客模式 · 数据不保存</div>'
    else:
        user_line = ""
    st.sidebar.markdown(
        f'{user_line}<div class="cc-side-profile"><div class="cc-side-head">🧑‍🎓 我的画像{sample_badge}</div>'
        f'<div class="cc-side-summary">{html.escape(summary_line(p))}</div>'
        f'<div class="cc-side-progress"><div style="width:{pct}%"></div></div>'
        f'<div class="cc-side-pct">画像完整度 {pct}%</div>{sample_hint}</div>',
        unsafe_allow_html=True,
    )
    st.sidebar.page_link("pages/1_个人画像.py", label="修改我的画像", icon="✏️")
    if st.session_state.get("cc_user_id"):
        if st.sidebar.button("🚪 退出登录", key="cc_logout_btn", width="stretch"):
            logout()
            st.rerun()
    elif st.session_state.get("cc_guest_mode"):
        if st.sidebar.button("🔑 登录 / 注册", key="cc_guest_login_btn", width="stretch"):
            logout()
            st.rerun()


def card(icon: str, title: str, body: str) -> None:
    st.markdown(
        f'<div class="cc-card"><div class="cc-icon">{icon}</div>'
        f'<div class="cc-card-title">{html.escape(title)}</div>'
        f'<div class="cc-card-body">{html.escape(body)}</div></div>',
        unsafe_allow_html=True,
    )


def pill(text: str, kind: str = "") -> str:
    return f'<span class="cc-pill {kind}">{html.escape(text)}</span>'


def score_color(score: float) -> str:
    if score >= 80:
        return "#4f46e5"
    if score >= 65:
        return "#0891b2"
    if score >= 50:
        return "#d97706"
    return "#64748b"
