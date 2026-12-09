import re

from sqlalchemy import create_engine, text

from ..config import settings

_engine = None

_FORBIDDEN = (
    "insert", "update", "delete", "drop", "alter",
    "truncate", "merge", "exec", "execute", "grant", "revoke", "create",
)

_LEADING_LINE_COMMENT = re.compile(r"^\s*--[^\n]*\n?")
_LEADING_BLOCK_COMMENT = re.compile(r"^\s*/\*.*?\*/", re.S)


def get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(settings.db_connection_string, pool_pre_ping=True)
    return _engine


def _strip_leading_comments(sql: str) -> str:
    """يزيل أي تعليقات SQL (-- أو /* */) من بداية النص، لأن النموذج قد يضيف تعليقاً
    توضيحياً قبل الاستعلام (مثلاً ليوضح أن جزءاً من السؤال غير مدعوم بالبيانات)،
    وهذا لا يعني أن الاستعلام غير آمن - فقط نتحقق من الأمان على الجزء التنفيذي الفعلي."""
    s = sql.strip()
    changed = True
    while changed:
        changed = False
        m = _LEADING_LINE_COMMENT.match(s)
        if m:
            s = s[m.end():].strip()
            changed = True
            continue
        m = _LEADING_BLOCK_COMMENT.match(s)
        if m:
            s = s[m.end():].strip()
            changed = True
    return s


def is_safe_select(sql: str) -> bool:
    s = _strip_leading_comments(sql).lower().rstrip(";")
    if not (s.startswith("select") or s.startswith("with")):
        return False
    padded = f" {s} "
    return not any(f" {kw} " in padded or s.startswith(kw + " ") for kw in _FORBIDDEN)


def run_query(sql: str, max_rows: int = 200):
    if not is_safe_select(sql):
        raise ValueError("مسموح فقط باستعلامات SELECT / CTE للقراءة فقط.")
    engine = get_engine()
    with engine.connect() as conn:
        result = conn.execute(text(sql))
        columns = list(result.keys())
        rows = [dict(zip(columns, r)) for r in result.fetchmany(max_rows)]
    return columns, rows