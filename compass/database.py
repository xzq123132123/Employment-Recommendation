# -*- coding: utf-8 -*-
"""Career Compass PostgreSQL 数据层（Streamlit Cloud 云端使用）。

登录用户的账号、画像和打卡写入 PostgreSQL；游客只存在 st.session_state。
app_settings 表还用于保存服务端设置（例如智谱 GLM API Key）。

配置方式（任选其一）：
  Streamlit Cloud → App settings → Secrets:
      DATABASE_URL = "postgresql://user:password@host:5432/dbname?sslmode=require"
  或本地环境变量 DATABASE_URL。
"""
from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager

def _secret(name: str):
    """从 st.secrets 读一个值（兼容没有 secrets 文件的本地环境）。"""
    try:
        import streamlit as st

        try:
            v = st.secrets.get(name)
            if v:
                return str(v)
        except Exception:
            pass
        if name == "DATABASE_URL":
            try:
                db = st.secrets.get("database", {})
                if isinstance(db, dict) and db.get("url"):
                    return str(db["url"])
            except Exception:
                pass
    except Exception:
        pass
    return None


def get_database_url() -> str | None:
    return os.environ.get("DATABASE_URL") or _secret("DATABASE_URL")


def is_database_configured() -> bool:
    return bool(get_database_url())


@contextmanager
def get_connection():
    """打开一个 PostgreSQL 连接，退出时自动 commit/close。"""
    import psycopg

    url = get_database_url()
    if not url:
        raise RuntimeError("DATABASE_URL not configured")
    conn = psycopg.connect(url, connect_timeout=5)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


_schema_ready = False
_schema_lock = threading.Lock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cc_users (
    id BIGSERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_admin BOOLEAN NOT NULL DEFAULT FALSE,
    last_login_at TIMESTAMPTZ
);
CREATE UNIQUE INDEX IF NOT EXISTS cc_users_username_lower_idx ON cc_users (lower(username));
ALTER TABLE cc_users ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE cc_users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE cc_users ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS cc_checkins (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL DEFAULT 'owner',
    study_date DATE NOT NULL,
    study_time TEXT DEFAULT '',
    course_id TEXT NOT NULL,
    minutes INTEGER NOT NULL DEFAULT 30,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS cc_completed_courses (
    user_id TEXT NOT NULL DEFAULT 'owner',
    course_id TEXT NOT NULL,
    PRIMARY KEY (user_id, course_id)
);
CREATE TABLE IF NOT EXISTS cc_profiles (
    user_id TEXT PRIMARY KEY,
    profile JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS cc_advisor_messages (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL DEFAULT 'legacy',
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE cc_advisor_messages ADD COLUMN IF NOT EXISTS conversation_id TEXT NOT NULL DEFAULT 'legacy';
CREATE INDEX IF NOT EXISTS cc_advisor_messages_user_id_idx ON cc_advisor_messages (user_id, id);
CREATE INDEX IF NOT EXISTS cc_advisor_messages_user_conv_idx ON cc_advisor_messages (user_id, conversation_id, id);
CREATE TABLE IF NOT EXISTS cc_advisor_feedback (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    message_index INTEGER NOT NULL,
    rating SMALLINT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    question TEXT NOT NULL DEFAULT '',
    answer_snippet TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, conversation_id, message_index)
);
CREATE INDEX IF NOT EXISTS cc_advisor_feedback_user_idx ON cc_advisor_feedback (user_id, id);
CREATE TABLE IF NOT EXISTS cc_user_memory (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    memory_key TEXT NOT NULL,
    content TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, memory_key)
);
CREATE INDEX IF NOT EXISTS cc_user_memory_user_idx ON cc_user_memory (user_id, updated_at DESC);
CREATE TABLE IF NOT EXISTS cc_admin_logs (
    id BIGSERIAL PRIMARY KEY,
    admin_username TEXT NOT NULL,
    action TEXT NOT NULL,
    target_user_id BIGINT,
    target_username TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS cc_password_reset_requests (
    id BIGSERIAL PRIMARY KEY,
    username TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    handled_at TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS cc_learning_goals (
    user_id TEXT PRIMARY KEY,
    goal JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS cc_interview_sessions (
    user_id TEXT PRIMARY KEY,
    state JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS cc_agent_runs (
    id BIGSERIAL PRIMARY KEY,
    run_id TEXT UNIQUE NOT NULL,
    user_id TEXT NOT NULL DEFAULT 'guest',
    goal_text TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'completed',
    decision_source TEXT NOT NULL DEFAULT 'rule',
    parsed JSONB NOT NULL DEFAULT '{}'::jsonb,
    steps JSONB NOT NULL DEFAULT '[]'::jsonb,
    result JSONB NOT NULL DEFAULT '{}'::jsonb,
    evaluation JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS cc_agent_runs_user_id_idx ON cc_agent_runs (user_id, id);
CREATE TABLE IF NOT EXISTS cc_user_kb_docs (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '学习笔记',
    filename TEXT NOT NULL DEFAULT '',
    raw_text TEXT NOT NULL DEFAULT '',
    char_count INTEGER NOT NULL DEFAULT 0,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    has_vectors BOOLEAN NOT NULL DEFAULT FALSE,
    embedding_model TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, doc_id)
);
CREATE INDEX IF NOT EXISTS cc_user_kb_docs_user_idx ON cc_user_kb_docs (user_id, id DESC);
CREATE TABLE IF NOT EXISTS cc_user_kb_chunks (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '学习笔记',
    content TEXT NOT NULL,
    embedding_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, doc_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS cc_user_kb_chunks_user_idx ON cc_user_kb_chunks (user_id, doc_id, chunk_index);
"""

_pgvector_ready: bool | None = None


def is_pgvector_available() -> bool:
    return bool(_pgvector_ready)


def ensure_schema() -> None:
    """首次连接时自动建表（幂等、线程安全）；在支持的 Neon PostgreSQL 上自动启用 pgvector。"""
    global _schema_ready, _pgvector_ready
    if _schema_ready:
        return
    with _schema_lock:
        if _schema_ready:
            return
        with get_connection() as conn:
            for stmt in _SCHEMA.split(";"):
                if stmt.strip():
                    conn.execute(stmt)
            conn.execute("ALTER TABLE cc_user_kb_docs ADD COLUMN IF NOT EXISTS raw_text TEXT NOT NULL DEFAULT ''")
        try:
            with get_connection() as conn:
                conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
                conn.execute("ALTER TABLE cc_user_kb_chunks ADD COLUMN IF NOT EXISTS embedding vector")
            _pgvector_ready = True
        except Exception:
            _pgvector_ready = False
        _schema_ready = True


def load_profile_record(user_id: str) -> dict | None:
    if not is_database_configured():
        return None
    ensure_schema()
    with get_connection() as conn:
        cur = conn.execute("SELECT profile FROM cc_profiles WHERE user_id = %s", (user_id,))
        row = cur.fetchone()
        return row[0] if row else None


def save_profile_record(user_id: str, profile: dict) -> None:
    if not is_database_configured():
        return
    import json

    ensure_schema()
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO cc_profiles (user_id, profile, updated_at)
               VALUES (%s, %s::jsonb, now())
               ON CONFLICT (user_id) DO UPDATE SET profile = EXCLUDED.profile, updated_at = now()""",
            (user_id, json.dumps(profile, ensure_ascii=False)),
        )


_APP_SETTINGS_CACHE: dict[str, tuple[float, str | None]] = {}
_APP_SETTINGS_TTL_SEC = 300.0


def clear_app_setting_cache() -> None:
    _APP_SETTINGS_CACHE.clear()


def get_app_setting(key: str) -> str | None:
    """从数据库 app_settings 表读一个服务端设置（不会返回给前端）。

    仅缓存成功的查询结果（带 TTL），瞬时数据库异常不会被永久缓存成 None。
    """
    if not is_database_configured():
        return None
    cached = _APP_SETTINGS_CACHE.get(key)
    now = time.monotonic()
    if cached is not None and now - cached[0] < _APP_SETTINGS_TTL_SEC:
        return cached[1]
    try:
        ensure_schema()
        with get_connection() as conn:
            cur = conn.execute("SELECT value FROM app_settings WHERE key = %s", (key,))
            row = cur.fetchone()
            val = str(row[0]) if row else None
        _APP_SETTINGS_CACHE[key] = (now, val)
        return val
    except Exception:
        return None


get_app_setting.cache_clear = clear_app_setting_cache  # type: ignore[attr-defined]


def get_glm_api_key() -> str | None:
    """智谱 GLM API Key：先读 Streamlit Secrets / 环境变量（快），未配置再读 app_settings。

    同时兼容旧变量名 DEEPSEEK_API_KEY（仅作为读取回退，调用的是 GLM）。
    """
    fast = (
        _secret("GLM_API_KEY")
        or os.environ.get("GLM_API_KEY")
        or _secret("DEEPSEEK_API_KEY")
        or os.environ.get("DEEPSEEK_API_KEY")
    )
    if fast:
        return fast
    return get_app_setting("glm_api_key") or get_app_setting("deepseek_api_key")


def get_glm_base_url() -> str:
    """GLM 平台 Base URL（默认：并行科技 Paratera 的 OpenAI 兼容网关）。"""
    value = (
        _secret("GLM_API_BASE_URL")
        or _secret("GLM_BASE_URL")
        or os.environ.get("GLM_API_BASE_URL")
        or os.environ.get("GLM_BASE_URL")
        or get_app_setting("glm_base_url")
        or "https://llmapi.paratera.com/v1"
    )
    return str(value).strip().rstrip("/")


def get_glm_model() -> str:
    """GLM 模型名（Paratera /v1/models 中确认可用：GLM-4-Flash）。"""
    return str(
        _secret("GLM_MODEL")
        or os.environ.get("GLM_MODEL")
        or get_app_setting("glm_model")
        or "GLM-4-Flash"
    ).strip()


def get_embedding_api_key() -> str | None:
    """向量模型 API Key：优先 EMBEDDING_API_KEY，未配则复用 GLM_API_KEY（如 Paratera 同一 Key）。"""
    fast = _secret("EMBEDDING_API_KEY") or os.environ.get("EMBEDDING_API_KEY")
    if fast:
        return fast
    db_val = get_app_setting("embedding_api_key")
    if db_val:
        return db_val
    return get_glm_api_key()


def get_embedding_base_url() -> str:
    """向量模型 Base URL：优先 EMBEDDING_BASE_URL，未配则复用 GLM_BASE_URL。"""
    val = (
        _secret("EMBEDDING_API_BASE_URL")
        or _secret("EMBEDDING_BASE_URL")
        or os.environ.get("EMBEDDING_API_BASE_URL")
        or os.environ.get("EMBEDDING_BASE_URL")
        or get_app_setting("embedding_base_url")
    )
    if val:
        return str(val).strip().rstrip("/")
    return get_glm_base_url()


def get_embedding_model() -> str | None:
    """显式配置的向量模型名（未配置时返回 None，由知识库自动探测 /v1/models）。"""
    val = (
        _secret("EMBEDDING_MODEL")
        or os.environ.get("EMBEDDING_MODEL")
        or get_app_setting("embedding_model")
    )
    return str(val).strip() if val else None


def list_users_for_admin() -> list[dict]:
    """管理员后台：读取所有注册账号（绝不返回 password_hash）。"""
    if not is_database_configured():
        return []
    ensure_schema()
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT u.id, u.username, u.created_at, u.last_login_at, u.is_active, u.is_admin,
                      (SELECT count(*) FROM cc_checkins c WHERE c.user_id = u.id::text),
                      (SELECT count(*) FROM cc_completed_courses cc WHERE cc.user_id = u.id::text),
                      (SELECT count(*) FROM cc_advisor_messages m WHERE m.user_id = u.id::text),
                      (SELECT count(*) FROM cc_learning_goals g WHERE g.user_id = u.id::text),
                      (SELECT count(*) FROM cc_agent_runs ar WHERE ar.user_id = u.id::text)
               FROM cc_users u ORDER BY u.id DESC"""
        ).fetchall()
    return [
        {"id": r[0], "username": r[1], "created_at": r[2], "last_login_at": r[3],
         "is_active": bool(r[4]), "is_admin": bool(r[5]),
         "checkins": r[6], "completed_courses": r[7], "advisor_messages": r[8],
         "learning_goals": r[9], "agent_runs": r[10]}
        for r in rows
    ]


def set_user_active(user_id: int, active: bool, admin_username: str | None = None) -> tuple[bool, str]:
    """管理员后台：启用/停用一个注册账号。"""
    if not is_database_configured():
        return False, "未配置数据库"
    ensure_schema()
    with get_connection() as conn:
        row = conn.execute("SELECT username, is_admin FROM cc_users WHERE id = %s", (int(user_id),)).fetchone()
        if not row:
            return False, "账号不存在"
        if not active and row[1]:
            return False, "该账号是管理员，不能在此停用"
        conn.execute("UPDATE cc_users SET is_active = %s WHERE id = %s", (bool(active), int(user_id)))
        if admin_username:
            conn.execute(
                "INSERT INTO cc_admin_logs (admin_username, action, target_user_id, target_username, detail) "
                "VALUES (%s, %s, %s, %s, %s)",
                (admin_username, "启用账号" if active else "停用账号", int(user_id), row[0], ""),
            )
    return True, f"账号「{row[0]}」已{'启用' if active else '停用'}"


def log_admin_action(admin_username: str, action: str, target_user_id: int | None,
                     target_username: str = "", detail: str = "") -> None:
    """管理员操作审计日志。"""
    if not is_database_configured():
        return
    ensure_schema()
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO cc_admin_logs (admin_username, action, target_user_id, target_username, detail) "
            "VALUES (%s, %s, %s, %s, %s)",
            (admin_username, action, target_user_id, target_username, detail),
        )


def list_admin_logs(limit: int = 100) -> list[dict]:
    """读取最近的管理员操作记录。"""
    if not is_database_configured():
        return []
    ensure_schema()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, admin_username, action, target_user_id, target_username, detail, created_at "
            "FROM cc_admin_logs ORDER BY id DESC LIMIT %s", (int(max(1, limit)),),
        ).fetchall()
    return [
        {"id": r[0], "admin_username": r[1], "action": r[2], "target_user_id": r[3],
         "target_username": r[4], "detail": r[5], "created_at": r[6]}
        for r in rows
    ]


def create_password_reset_request(username: str, note: str = "") -> tuple[bool, str]:
    """登录页「忘记密码」：登记找回申请，由管理员在后台核对后重置（不暴露账号是否存在，防重复刷单）。"""
    name = (username or "").strip()
    if not name:
        return False, "请输入要找回的注册账号"
    if not is_database_configured():
        return False, "未配置数据库，无法提交找回申请"
    try:
        ensure_schema()
        with get_connection() as conn:
            row = conn.execute("SELECT id, username FROM cc_users WHERE lower(username) = lower(%s)", (name,)).fetchone()
            if row:
                pending = conn.execute(
                    "SELECT id FROM cc_password_reset_requests "
                    "WHERE lower(username) = lower(%s) AND status = 'pending' LIMIT 1",
                    (row[1],),
                ).fetchone()
                if pending:
                    return True, "✅ 你已提交过待处理的找回申请，请耐心等待管理员处理"
                conn.execute(
                    "INSERT INTO cc_password_reset_requests (username, note) VALUES (%s, %s)",
                    (row[1], (note or "").strip()[:300]),
                )
        return True, "✅ 找回申请已提交：若该账号存在，管理员会在后台核对后为你重置密码"
    except Exception:
        return False, "提交失败：数据库连接异常，请稍后再试"


def list_password_reset_requests(limit: int = 100) -> list[dict]:
    if not is_database_configured():
        return []
    ensure_schema()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, username, note, status, created_at, handled_at FROM cc_password_reset_requests "
            "ORDER BY id DESC LIMIT %s", (int(max(1, limit)),),
        ).fetchall()
    return [{"id": r[0], "username": r[1], "note": r[2], "status": r[3], "created_at": r[4], "handled_at": r[5]}
            for r in rows]


def mark_password_reset_request_done(request_id: int, admin_username: str | None = None) -> None:
    if not is_database_configured():
        return
    ensure_schema()
    with get_connection() as conn:
        row = conn.execute("SELECT username, note FROM cc_password_reset_requests WHERE id = %s",
                           (int(request_id),)).fetchone()
        conn.execute("UPDATE cc_password_reset_requests SET status = 'handled', handled_at = now() WHERE id = %s",
                     (int(request_id),))
    if row and admin_username:
        try:
            log_admin_action(admin_username, "处理密码找回申请", None, row[0], f"申请 #{request_id}: {(row[1] or '')[:100]}")
        except Exception:
            pass


def load_goal_record(user_id: str) -> dict | None:
    if not is_database_configured() or not user_id:
        return None
    ensure_schema()
    with get_connection() as conn:
        row = conn.execute("SELECT goal FROM cc_learning_goals WHERE user_id = %s", (str(user_id),)).fetchone()
    return row[0] if row else None


def save_goal_record(user_id: str, goal: dict) -> None:
    if not is_database_configured() or not user_id:
        return
    import json

    ensure_schema()
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO cc_learning_goals (user_id, goal, updated_at)
               VALUES (%s, %s::jsonb, now())
               ON CONFLICT (user_id) DO UPDATE SET goal = EXCLUDED.goal, updated_at = now()""",
            (str(user_id), json.dumps(goal, ensure_ascii=False)),
        )


def clear_goal_record(user_id: str) -> None:
    if not is_database_configured() or not user_id:
        return
    ensure_schema()
    with get_connection() as conn:
        conn.execute("DELETE FROM cc_learning_goals WHERE user_id = %s", (str(user_id),))


def load_interview_state_db(user_id: str) -> dict | None:
    """长程断点续跑：读取用户进行中/最近一次模拟面试状态。"""
    if not is_database_configured() or not user_id:
        return None
    ensure_schema()
    with get_connection() as conn:
        row = conn.execute("SELECT state FROM cc_interview_sessions WHERE user_id = %s", (str(user_id),)).fetchone()
    return dict(row[0]) if row and isinstance(row[0], dict) else None


def save_interview_state_db(user_id: str, state: dict | None) -> None:
    """长程断点续跑：保存或清空用户模拟面试状态。"""
    if not is_database_configured() or not user_id:
        return
    import json

    ensure_schema()
    with get_connection() as conn:
        if state is None:
            conn.execute("DELETE FROM cc_interview_sessions WHERE user_id = %s", (str(user_id),))
        else:
            conn.execute(
                """INSERT INTO cc_interview_sessions (user_id, state, updated_at)
                   VALUES (%s, %s::jsonb, now())
                   ON CONFLICT (user_id) DO UPDATE SET state = EXCLUDED.state, updated_at = now()""",
                (str(user_id), json.dumps(state, ensure_ascii=False)),
            )


def save_agent_run_record(user_id: str, run: dict) -> None:
    """保存一次目标学习 Agent 的运行轨迹（可审计的 steps + 结果 + 评估）。"""
    if not is_database_configured() or not user_id:
        return
    import json

    ensure_schema()
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO cc_agent_runs
               (run_id, user_id, goal_text, status, decision_source, parsed, steps, result, evaluation)
               VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb)
               ON CONFLICT (run_id) DO NOTHING""",
            (str(run.get("run_id", "")), str(user_id), str(run.get("goal_text", "")), str(run.get("status", "")),
             str(run.get("decision_source", "rule")), json.dumps(run.get("parsed", {}), ensure_ascii=False),
             json.dumps(run.get("steps", []), ensure_ascii=False), json.dumps(run.get("draft") or run.get("result") or {}, ensure_ascii=False),
             json.dumps(run.get("evaluation", {}), ensure_ascii=False)),
        )


def load_agent_runs(user_id: str, limit: int = 20) -> list[dict]:
    """按时间倒序读用户的 Agent 运行记录。"""
    if not is_database_configured() or not user_id:
        return []
    ensure_schema()
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT run_id, goal_text, status, decision_source, parsed, steps, result, evaluation, created_at
               FROM cc_agent_runs WHERE user_id = %s ORDER BY id DESC LIMIT %s""",
            (str(user_id), int(max(1, limit))),
        ).fetchall()
    return [{"run_id": r[0], "goal_text": r[1], "status": r[2], "decision_source": r[3], "parsed": r[4],
             "steps": r[5], "draft": r[6], "evaluation": r[7], "created_at": str(r[8])} for r in rows]


def load_all_agent_runs_for_admin(limit: int = 300) -> list[dict]:
    """管理员观测看板：按时间倒序读取全站 Agent 运行轨迹。"""
    if not is_database_configured():
        return []
    ensure_schema()
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT run_id, user_id, goal_text, status, decision_source, steps, evaluation, created_at
               FROM cc_agent_runs ORDER BY id DESC LIMIT %s""",
            (int(max(1, limit)),),
        ).fetchall()
    return [
        {
            "run_id": r[0], "user_id": r[1], "goal_text": r[2], "status": r[3],
            "decision_source": r[4], "steps": r[5] or [], "evaluation": r[6] or {},
            "created_at": str(r[7])[:16],
        }
        for r in rows
    ]


def load_all_advisor_feedback_for_admin(limit: int = 300) -> list[dict]:
    """管理员观测看板：读取全站 AI 对话 👍/👎 用户反馈。"""
    if not is_database_configured():
        return []
    ensure_schema()
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT user_id, conversation_id, rating, reason, question, created_at
               FROM cc_advisor_feedback ORDER BY id DESC LIMIT %s""",
            (int(max(1, limit)),),
        ).fetchall()
    return [
        {
            "user_id": r[0], "conversation_id": r[1], "rating": int(r[2] or 0),
            "reason": r[3] or "", "question": r[4] or "", "created_at": str(r[5])[:16],
        }
        for r in rows
    ]


def set_app_setting(key: str, value: str) -> None:
    """写入 app_settings（管理脚本/初始化用，页面绝不调用）。"""
    ensure_schema()
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO app_settings (key, value, updated_at)
               VALUES (%s, %s, now())
               ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()""",
            (key, value),
        )
    get_app_setting.cache_clear()


def load_advisor_messages(user_id: str, limit: int = 100, conversation_id: str | None = None) -> list[dict]:
    """按时间顺序读取用户的 AI 学习顾问历史对话（可按对话选择）。"""
    if not is_database_configured():
        return []
    ensure_schema()
    with get_connection() as conn:
        if conversation_id is None:
            rows = conn.execute(
                """SELECT role, content FROM (
                       SELECT id, role, content
                       FROM cc_advisor_messages
                       WHERE user_id = %s
                       ORDER BY id DESC
                       LIMIT %s
                   ) sub
                   ORDER BY id ASC""",
                (str(user_id), int(max(1, limit))),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT role, content FROM (
                       SELECT id, role, content
                       FROM cc_advisor_messages
                       WHERE user_id = %s AND conversation_id = %s
                       ORDER BY id DESC
                       LIMIT %s
                   ) sub
                   ORDER BY id ASC""",
                (str(user_id), str(conversation_id), int(max(1, limit))),
            ).fetchall()
    return [{"role": r[0], "content": r[1]} for r in rows]


def append_advisor_messages(user_id: str, messages: list[dict], conversation_id: str = "legacy") -> None:
    """追加保存一条或多条 AI 学习顾问对话记录。"""
    if not is_database_configured() or not messages:
        return
    ensure_schema()
    with get_connection() as conn:
        for m in messages:
            role = str(m.get("role", "")).strip()
            content = str(m.get("content", ""))
            if role in ("user", "assistant") and content:
                conn.execute(
                    "INSERT INTO cc_advisor_messages (user_id, conversation_id, role, content) VALUES (%s, %s, %s, %s)",
                    (str(user_id), str(conversation_id), role, content),
                )


def clear_advisor_messages(user_id: str, conversation_id: str | None = None) -> None:
    """清空指定用户全部对话；传 conversation_id 时只清空该对话及关联反馈。"""
    if not is_database_configured():
        return
    ensure_schema()
    with get_connection() as conn:
        if conversation_id is None:
            conn.execute("DELETE FROM cc_advisor_messages WHERE user_id = %s", (str(user_id),))
            conn.execute("DELETE FROM cc_advisor_feedback WHERE user_id = %s", (str(user_id),))
        else:
            conn.execute("DELETE FROM cc_advisor_messages WHERE user_id = %s AND conversation_id = %s",
                         (str(user_id), str(conversation_id)))
            conn.execute("DELETE FROM cc_advisor_feedback WHERE user_id = %s AND conversation_id = %s",
                         (str(user_id), str(conversation_id)))


def list_advisor_conversations(user_id: str, limit: int = 30) -> list[dict]:
    """列出某用户的 AI 学习问答历史对话（按最近更新倒序）。"""
    if not is_database_configured() or not user_id:
        return []
    ensure_schema()
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT c.conversation_id, c.cnt, c.created_at, c.updated_at,
                      (SELECT m.content FROM cc_advisor_messages m
                       WHERE m.user_id = c.user_id AND m.conversation_id = c.conversation_id AND m.role = 'user'
                       ORDER BY m.id LIMIT 1)
               FROM (SELECT user_id, conversation_id, COUNT(*) AS cnt,
                            MIN(created_at) AS created_at, MAX(created_at) AS updated_at
                     FROM cc_advisor_messages
                     WHERE user_id = %s
                     GROUP BY user_id, conversation_id) c
               ORDER BY c.updated_at DESC
               LIMIT %s""",
            (str(user_id), int(max(1, limit))),
        ).fetchall()
    out = []
    for r in rows:
        text = " ".join(str(r[4] or "").split()) or "未命名对话"
        title = text[:28] + ("…" if len(text) > 28 else "")
        out.append({"id": r[0], "title": title, "count": int(r[1]),
                    "created_at": str(r[2])[:16], "updated_at": str(r[3])[:16]})
    return out


def save_advisor_feedback(user_id: str, conversation_id: str, message_index: int, rating: int,
                         reason: str = "", question: str = "", answer_snippet: str = "") -> bool:
    """保存一条 AI 学习问答的 👍/👎 反馈（同一会话同一回答只能保留一条，可改评）。"""
    if not is_database_configured() or not user_id:
        return False
    try:
        ensure_schema()
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO cc_advisor_feedback
                   (user_id, conversation_id, message_index, rating, reason, question, answer_snippet)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (user_id, conversation_id, message_index) DO UPDATE SET
                     rating = EXCLUDED.rating, reason = EXCLUDED.reason,
                     question = EXCLUDED.question, answer_snippet = EXCLUDED.answer_snippet,
                     created_at = now()""",
                (str(user_id), str(conversation_id), int(message_index), int(rating), (reason or "")[:500],
                 (question or "")[:500], (answer_snippet or "")[:500]),
            )
        return True
    except Exception:
        return False


def load_advisor_feedback(user_id: str, conversation_id: str | None = None, limit: int = 200) -> list[dict]:
    """读取用户的 AI 问答反馈（可按会话）。"""
    if not is_database_configured() or not user_id:
        return []
    ensure_schema()
    with get_connection() as conn:
        if conversation_id is None:
            rows = conn.execute(
                "SELECT message_index, rating, reason, question, answer_snippet, conversation_id, created_at "
                "FROM cc_advisor_feedback WHERE user_id = %s ORDER BY id DESC LIMIT %s",
                (str(user_id), int(max(1, limit)))).fetchall()
        else:
            rows = conn.execute(
                "SELECT message_index, rating, reason, question, answer_snippet, conversation_id, created_at "
                "FROM cc_advisor_feedback WHERE user_id = %s AND conversation_id = %s ORDER BY message_index",
                (str(user_id), str(conversation_id))).fetchall()
    return [{"message_index": int(r[0]), "rating": int(r[1]), "reason": r[2] or "",
             "question": r[3] or "", "answer_snippet": r[4] or "", "conversation_id": r[5],
             "created_at": str(r[6])[:16]} for r in rows]


def list_user_memories(user_id: str, limit: int = 50) -> list[dict]:
    """长期记忆：用户的学习偏好/习惯（跨会话保存）。"""
    if not is_database_configured() or not user_id:
        return []
    ensure_schema()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT memory_key, content, source, updated_at FROM cc_user_memory "
            "WHERE user_id = %s ORDER BY updated_at DESC LIMIT %s", (str(user_id), int(max(1, limit)))).fetchall()
    return [{"key": r[0], "content": r[1], "source": r[2], "updated_at": str(r[3])[:16]} for r in rows]


def save_user_memory(user_id: str, content: str, source: str = "manual") -> bool:
    text = " ".join(str(content or "").split())[:200]
    if not text or not is_database_configured() or not user_id:
        return False
    try:
        ensure_schema()
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO cc_user_memory (user_id, memory_key, content, source)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (user_id, memory_key) DO UPDATE SET
                     content = EXCLUDED.content, source = EXCLUDED.source, updated_at = now()""",
                (str(user_id), text, text, (source or "manual")[:30]))
        return True
    except Exception:
        return False


def delete_user_memory(user_id: str, memory_key: str) -> bool:
    if not is_database_configured() or not user_id:
        return False
    try:
        ensure_schema()
        with get_connection() as conn:
            conn.execute("DELETE FROM cc_user_memory WHERE user_id = %s AND memory_key = %s",
                         (str(user_id), str(memory_key)))
        return True
    except Exception:
        return False


def list_kb_docs_db(user_id: str) -> list[dict]:
    if not is_database_configured() or not user_id:
        return []
    ensure_schema()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT doc_id, title, category, filename, char_count, chunk_count, has_vectors, embedding_model, created_at "
            "FROM cc_user_kb_docs WHERE user_id = %s ORDER BY id DESC",
            (str(user_id),),
        ).fetchall()
    return [
        {
            "doc_id": r[0], "title": r[1], "category": r[2], "filename": r[3],
            "char_count": int(r[4] or 0), "chunk_count": int(r[5] or 0),
            "has_vectors": bool(r[6]), "embedding_model": r[7] or "", "created_at": str(r[8])[:16],
        }
        for r in rows
    ]


def save_kb_doc_db(user_id: str, doc: dict, chunks: list[dict]) -> bool:
    if not is_database_configured() or not user_id:
        return False
    import json

    ensure_schema()
    use_vec = is_pgvector_available()
    raw_text = str(doc.get("raw_text", "") or "")
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO cc_user_kb_docs
               (user_id, doc_id, title, category, filename, raw_text, char_count, chunk_count, has_vectors, embedding_model)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (user_id, doc_id) DO UPDATE SET
                 title = EXCLUDED.title, category = EXCLUDED.category, filename = EXCLUDED.filename,
                 raw_text = COALESCE(NULLIF(EXCLUDED.raw_text, ''), cc_user_kb_docs.raw_text),
                 char_count = EXCLUDED.char_count, chunk_count = EXCLUDED.chunk_count,
                 has_vectors = EXCLUDED.has_vectors, embedding_model = EXCLUDED.embedding_model""",
            (
                str(user_id), str(doc["doc_id"]), str(doc["title"])[:200], str(doc.get("category", "学习笔记"))[:40],
                str(doc.get("filename", ""))[:200], raw_text, int(doc.get("char_count", 0)), int(doc.get("chunk_count", len(chunks))),
                bool(doc.get("has_vectors", False)), str(doc.get("embedding_model", ""))[:120],
            ),
        )
        conn.execute("DELETE FROM cc_user_kb_chunks WHERE user_id = %s AND doc_id = %s", (str(user_id), str(doc["doc_id"])))
        for ch in chunks:
            emb = ch.get("embedding")
            emb_json = json.dumps(emb) if emb else None
            if use_vec and emb:
                vec_lit = "[" + ",".join(f"{float(v):.6f}" for v in emb) + "]"
                conn.execute(
                    """INSERT INTO cc_user_kb_chunks
                       (user_id, doc_id, chunk_index, title, category, content, embedding_json, embedding)
                       VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::vector)""",
                    (str(user_id), str(doc["doc_id"]), int(ch["chunk_index"]), str(doc["title"])[:200],
                     str(doc.get("category", "学习笔记"))[:40], str(ch["content"]), emb_json, vec_lit),
                )
            else:
                conn.execute(
                    """INSERT INTO cc_user_kb_chunks
                       (user_id, doc_id, chunk_index, title, category, content, embedding_json)
                       VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)""",
                    (str(user_id), str(doc["doc_id"]), int(ch["chunk_index"]), str(doc["title"])[:200],
                     str(doc.get("category", "学习笔记"))[:40], str(ch["content"]), emb_json),
                )
    return True


def load_kb_doc_raw_text_db(user_id: str, doc_id: str) -> str:
    """按需读取单份文档的完整原文（仅点击编辑时调用，列表页不查全文）。"""
    if not is_database_configured() or not user_id or not doc_id:
        return ""
    ensure_schema()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT raw_text FROM cc_user_kb_docs WHERE user_id = %s AND doc_id = %s",
            (str(user_id), str(doc_id)),
        ).fetchone()
    return str(row[0] or "") if row else ""


def load_kb_chunks_db(user_id: str, category: str | None = None) -> list[dict]:
    if not is_database_configured() or not user_id:
        return []
    ensure_schema()
    with get_connection() as conn:
        if category:
            rows = conn.execute(
                "SELECT doc_id, chunk_index, title, category, content, embedding_json "
                "FROM cc_user_kb_chunks WHERE user_id = %s AND category = %s ORDER BY id",
                (str(user_id), str(category)),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT doc_id, chunk_index, title, category, content, embedding_json "
                "FROM cc_user_kb_chunks WHERE user_id = %s ORDER BY id",
                (str(user_id),),
            ).fetchall()
    return [
        {
            "doc_id": r[0], "chunk_index": int(r[1]), "title": r[2],
            "category": r[3], "content": r[4], "embedding": r[5] if isinstance(r[5], list) else None,
        }
        for r in rows
    ]


def delete_kb_doc_db(user_id: str, doc_id: str) -> bool:
    if not is_database_configured() or not user_id:
        return False
    ensure_schema()
    with get_connection() as conn:
        conn.execute("DELETE FROM cc_user_kb_chunks WHERE user_id = %s AND doc_id = %s", (str(user_id), str(doc_id)))
        conn.execute("DELETE FROM cc_user_kb_docs WHERE user_id = %s AND doc_id = %s", (str(user_id), str(doc_id)))
    return True
