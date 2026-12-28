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
_CSS_MTIME: float = 0.0

_SCROLL_TOP_JS = """
<script>
(function () {
  try {
    var p = window.parent;
    var path = p.location.pathname + p.location.search;
    if (p.__ccLastPath !== path) {
      p.__ccLastPath = path;
      var toTop = function () {
        p.scrollTo(0, 0);
        p.document.documentElement.scrollTop = 0;
        p.document.body.scrollTop = 0;
        var nodes = p.document.querySelectorAll('*');
        for (var i = 0; i < nodes.length; i++) {
          try { if (nodes[i].scrollTop) nodes[i].scrollTop = 0; } catch (e) {}
        }
      };
      toTop();
      // 页面内容稍后才渲染完：延迟几次，避免停在上一页的滚动位置
      setTimeout(toTop, 150);
      setTimeout(toTop, 450);
      setTimeout(toTop, 900);
    }
  } catch (e) {}
})();
</script>
"""


def _reset_scroll_on_nav() -> None:
    """Streamlit 切换页面会保留上一页的滚动位置；路由变化时把主区和侧栏滚回顶部。"""
    try:
        if hasattr(st, "iframe"):
            st.iframe(_SCROLL_TOP_JS, height=1, width=1)
        else:
            import streamlit.components.v1 as components

            components.html(_SCROLL_TOP_JS, height=0, width=0)
    except Exception:
        pass


def inject_css() -> None:
    global _CSS_TEXT, _CSS_MTIME
    # Streamlit 每次 rerun 都会重建 DOM，所以 <style> 必须每次重新注入；按文件修改时间缓存，兼顾性能与热更新。
    css_file = _ROOT / "assets" / "style.css"
    if css_file.exists():
        mtime = css_file.stat().st_mtime
        if _CSS_TEXT is None or mtime != _CSS_MTIME:
            _CSS_TEXT = css_file.read_text(encoding="utf-8")
            _CSS_MTIME = mtime
        st.markdown(f"<style>{_CSS_TEXT}</style>", unsafe_allow_html=True)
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


def hero(eyebrow: str, title: str, subtitle: str, chips: list[str] | None = None, extra_html: str = "") -> None:
    chips_html = "".join(f'<span class="cc-chip">{html.escape(c)}</span>' for c in (chips or []))
    st.markdown(
        f"""
        <div class="cc-hero">
            <div class="cc-eyebrow">{html.escape(eyebrow)}</div>
            <h1>{html.escape(title)}</h1>
            <p>{html.escape(subtitle)}</p>
            <div class="cc-chip-row">{chips_html}</div>
            {extra_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


_HEADER_SVG_SPARK = (
    '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<circle cx="12" cy="12" r="9.5" opacity="0.88"/>'
    '<polygon points="15.8,8.2 13.4,13.4 8.2,15.8 10.6,10.6" fill="currentColor" stroke="none"/>'
    '</svg>'
)


def compact_header(eyebrow: str, title: str, subtitle: str, chips: list[str] | None = None) -> None:
    """统一的轻量页头：带渐变矢量徽章，避免云端 Linux 黑白 Emoji 退化。"""
    clean_title = title.lstrip("🤖🧭🗺️📚🗓️✅📄⚙️🎓📖🛡️🧑‍🎓💬 ").strip() or title
    chips_html = "".join(f'<span class="cc-chip">{html.escape(c)}</span>' for c in (chips or []))
    chips_block = f'<div class="cc-chip-row">{chips_html}</div>' if chips else ""
    st.markdown(
        f'<div class="cc-compact-head">'
        f'<div class="cc-head-top">'
        f'<div class="cc-head-badge">{_HEADER_SVG_SPARK}</div>'
        f'<div><div class="cc-eyebrow">{html.escape(eyebrow)}</div>'
        f'<h1>{html.escape(clean_title)}</h1></div></div>'
        f'<p>{html.escape(subtitle)}</p>'
        f'{chips_block}</div>',
        unsafe_allow_html=True,
    )


def _flow_guide_state() -> tuple[list[tuple[str, str, bool]], int | None]:
    """返回 5 步引导状态列表 [(文案, 页面文件路径, 是否完成), ...] 以及下一步索引。"""
    from .progress import load_progress
    from .database import is_database_configured, load_goal_record

    uid = st.session_state.get("cc_user_id")
    cur_prof = get_profile()
    has_profile = bool(st.session_state.get("cc_flow_profile_saved")) or cur_prof != DEFAULT_PROFILE
    has_direction = bool(st.session_state.get("cc_flow_direction_chosen")) or bool(cur_prof.get("target_directions"))
    has_route = bool(st.session_state.get("cc_flow_route_viewed"))
    goal = st.session_state.get("goal_agent")
    if goal is None and uid and is_database_configured():
        try:
            goal = load_goal_record(str(uid))
        except Exception:
            goal = None
    has_plan = bool(goal)
    try:
        has_check = bool(load_progress().get("checkins"))
    except Exception:
        has_check = False
    steps = [
        ("填画像", "pages/1_个人画像.py", has_profile),
        ("选方向", "pages/2_就业方向推荐.py", has_direction),
        ("看路线", "pages/3_学习路线.py", has_route),
        ("定计划", "pages/3_学习路线.py", has_plan),
        ("打卡复盘", "pages/11_学习打卡.py", has_check),
    ]
    next_i = next((i for i, (_, _, d) in enumerate(steps) if not d), None)
    return steps, next_i


def flow_guide_next_step() -> tuple[str, str] | None:
    """返回下一步的 (标签, 页面路径)，供首页用 st.page_link 跳转（不丢会话）。"""
    try:
        if st.session_state.get("cc_is_admin"):
            return None
        steps, next_i = _flow_guide_state()
        if next_i is not None:
            return steps[next_i][0], steps[next_i][1]
        return ("报告导出", "pages/7_报告导出.py")
    except Exception:
        return None


def flow_guide_html() -> str:
    """首页 hero 内嵌的「我的规划路线」5 步引导条（只在首页显示，不污染其它页面）。"""
    try:
        if st.session_state.get("cc_is_admin"):
            return ""
        steps, next_i = _flow_guide_state()
        chips = "".join(
            f'<span class="cc-flow-step {"cc-flow-done" if d else ("cc-flow-next" if i == next_i else "")}">'
            f'{"✅" if d else ("▶" if i == next_i else "○")} {i + 1}. {name}</span>'
            for i, (name, _, d) in enumerate(steps)
        )
        if next_i is not None:
            go = f'<span class="cc-flow-go">👉 下一步：{steps[next_i][0]}</span>'
        else:
            go = '<span class="cc-flow-go">🎉 5 步全部完成，去「报告导出」把规划带走</span>'
        return f'<div class="cc-flow-guide"><span class="cc-flow-title">🧭 我的规划路线</span>{chips}{go}</div>'
    except Exception:
        return ""


def sidebar_profile(show_profile_card: bool = True) -> None:
    """在侧边栏显示当前账号状态与画像缩影（在自带右侧画布的工作台可关闭画像卡去重）。"""
    if st.session_state.get("cc_is_admin") and st.session_state.get("cc_user_id"):
        uname = html.escape(str(st.session_state.get("cc_username", "admin")))
        st.sidebar.markdown(f'<div class="cc-side-user">🛡️ 管理员 · {uname}</div>', unsafe_allow_html=True)
        st.sidebar.page_link("admin/12_管理员后台.py", label="管理员后台", icon="🛡️")
        if st.sidebar.button("🚪 退出登录", key="cc_logout_btn", width="stretch"):
            logout()
            st.rerun()
        return

    if st.session_state.get("cc_username"):
        user_line = f'<div class="cc-side-user">👤 {html.escape(str(st.session_state["cc_username"]))} · 已登录</div>'
    elif st.session_state.get("cc_guest_mode"):
        user_line = '<div class="cc-side-user">👤 游客模式 · 数据不保存</div>'
    else:
        user_line = ""

    if show_profile_card:
        p = get_profile()
        pct = profile_completeness(p)
        sample_badge = ' <span class="cc-pill">示例画像</span>' if p == DEFAULT_PROFILE else ""
        sample_hint = '<div class="cc-side-sample">首次访问：点下方「修改我的画像」换成你的信息</div>' if p == DEFAULT_PROFILE else ""
        st.sidebar.markdown(
            f'{user_line}<div class="cc-side-profile"><div class="cc-side-head">🧑‍🎓 我的画像{sample_badge}</div>'
            f'<div class="cc-side-summary">{html.escape(summary_line(p))}</div>'
            f'<div class="cc-side-progress"><div style="width:{pct}%"></div></div>'
            f'<div class="cc-side-pct">画像完整度 {pct}%</div>{sample_hint}</div>',
            unsafe_allow_html=True,
        )
        st.sidebar.page_link("pages/1_个人画像.py", label="修改我的画像", icon="✏️")
    elif user_line:
        st.sidebar.markdown(user_line, unsafe_allow_html=True)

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
