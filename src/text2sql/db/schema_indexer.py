import hashlib
import json
import os

from langchain_chroma import Chroma
from langchain_community.embeddings import FastEmbedEmbeddings
from langchain_core.documents import Document
from sqlalchemy import inspect, text

from ..config import settings
from .connection import get_engine

# نموذج متعدد اللغات (عربي/إنجليزي) لأن أسئلة المستخدم عربية بينما أسماء
# الجداول/الأعمدة في المخطط إنجليزية. نموذج إنجليزي فقط يفشل بالاسترجاع الدلالي
# عبر اللغتين (cross-lingual retrieval). تم التحقق أن هذا النموذج مدعوم فعلياً
# ضمن fastembed.TextEmbedding.list_supported_models().
_EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

_COLUMNS_QUERY = text("""
    SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME, DATA_TYPE, IS_NULLABLE,
           CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE, ORDINAL_POSITION
    FROM INFORMATION_SCHEMA.COLUMNS
    ORDER BY TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION
""")


def _get_embeddings() -> FastEmbedEmbeddings:
    # embeddings محلية (onnx عبر fastembed) بدون الحاجة لمفتاح API خارجي
    return FastEmbedEmbeddings(model_name=_EMBED_MODEL)


def _format_type(row) -> str:
    dtype = row.DATA_TYPE
    if row.CHARACTER_MAXIMUM_LENGTH is not None:
        length = "MAX" if row.CHARACTER_MAXIMUM_LENGTH == -1 else row.CHARACTER_MAXIMUM_LENGTH
        return f"{dtype}({length})"
    if row.NUMERIC_PRECISION is not None and dtype.lower() in ("decimal", "numeric"):
        return f"{dtype}({row.NUMERIC_PRECISION}, {row.NUMERIC_SCALE or 0})"
    return dtype


def _fetch_columns_via_information_schema(engine) -> dict[tuple, list[dict]]:
    """مصدر أعمدة موثوق 100% يتجاوز تحليل الأنواع في SQLAlchemy، الذي قد يُسقط
    بصمت أعمدة بأنواع بيانات مخصصة (User-Defined Types) مثل Name في AdventureWorks
    بدون أي تحذير (بعكس hierarchyid/geography اللي تظهر كـ NULL على الأقل)."""
    result: dict[tuple, list[dict]] = {}
    with engine.connect() as conn:
        for row in conn.execute(_COLUMNS_QUERY):
            key = (row.TABLE_SCHEMA, row.TABLE_NAME)
            result.setdefault(key, []).append(
                {"name": row.COLUMN_NAME, "type": _format_type(row), "nullable": row.IS_NULLABLE == "YES"}
            )
    return result


def _hash(content: str) -> str:
    # تضمين اسم موديل الـ embeddings يضمن إعادة الفهرسة تلقائياً لو تغيّر النموذج مستقبلاً
    return hashlib.md5(f"{_EMBED_MODEL}::{content}".encode("utf-8")).hexdigest()


def reflect_schema() -> dict[str, str]:
    """يرجّع {table_id: content} من قاعدة البيانات الحيّة مباشرة (بدون كاش)."""
    engine = get_engine()
    insp = inspect(engine)
    tables: dict[str, str] = {}
    schemas = insp.get_schema_names() if hasattr(insp, "get_schema_names") else [None]

    try:
        columns_by_table = _fetch_columns_via_information_schema(engine)
    except Exception:
        # فشل الاستعلام (مثلاً على sqlite اللي ما يدعم INFORMATION_SCHEMA) -> fallback لـ SQLAlchemy
        columns_by_table = None

    for schema in schemas:
        if schema in ("information_schema", "sys", "guest"):
            continue
        for table in insp.get_table_names(schema=schema):
            key = (schema, table)
            if columns_by_table is not None and key in columns_by_table:
                cols = columns_by_table[key]
                col_lines = [
                    f"  - {c['name']} ({c['type']}){' NOT NULL' if not c['nullable'] else ''}" for c in cols
                ]
            else:
                raw_cols = insp.get_columns(table, schema=schema)
                col_lines = [
                    f"  - {c['name']} ({c['type']}){' NOT NULL' if not c.get('nullable', True) else ''}"
                    for c in raw_cols
                ]
            pk = insp.get_pk_constraint(table, schema=schema).get("constrained_columns", [])
            fks = insp.get_foreign_keys(table, schema=schema)
            fk_lines = [
                f"  - {fk['constrained_columns']} -> {fk['referred_table']}.{fk['referred_columns']}"
                for fk in fks
            ]
            table_id = f"{schema}.{table}" if schema else table
            content = (
                f"Table: {table_id}\nPrimary key: {pk}\nColumns:\n" + "\n".join(col_lines)
                + ("\nForeign keys:\n" + "\n".join(fk_lines) if fk_lines else "")
            )
            tables[table_id] = content
    return tables


def _load_cache() -> dict:
    if os.path.exists(settings.schema_cache_path):
        with open(settings.schema_cache_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_cache(cache: dict) -> None:
    with open(settings.schema_cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


def get_vectordb() -> Chroma:
    return Chroma(
        persist_directory=settings.chroma_persist_dir,
        embedding_function=_get_embeddings(),
        collection_name="schema_index",
    )


def build_index_incremental() -> dict:
    """
    يفهرس فقط الجداول الجديدة/المتغيّرة (بمقارنة hash)، ويحذف من Chroma الجداول
    المحذوفة من قاعدة البيانات. مهم جداً عند وجود عشرات/مئات الجداول.
    """
    live_tables = reflect_schema()
    old_cache = _load_cache()
    new_cache: dict = {}
    to_embed: list[Document] = []

    for table_id, content in live_tables.items():
        h = _hash(content)
        new_cache[table_id] = {"hash": h}
        if old_cache.get(table_id, {}).get("hash") != h:
            to_embed.append(Document(page_content=content, metadata={"table": table_id}))

    removed_tables = list(set(old_cache) - set(live_tables))

    vectordb = get_vectordb()
    if removed_tables:
        vectordb.delete(where={"table": {"$in": removed_tables}})
    if to_embed:
        updated_ids = [d.metadata["table"] for d in to_embed]
        try:
            # حذف أي نسخة قديمة لنفس المعرف قبل الإضافة (upsert آمن، يتجنب تعارض IDs)
            vectordb.delete(ids=updated_ids)
        except Exception:
            pass
        vectordb.add_documents(to_embed, ids=updated_ids)

    _save_cache(new_cache)
    return {
        "total_tables": len(live_tables),
        "updated_or_new": len(to_embed),
        "removed": len(removed_tables),
    }


# قاموس مصطلحات عربي↔إنجليزي لمصطلحات العمل الشائعة في AdventureWorks (ويصلح لأي قاعدة مشابهة).
# يُستخدم كطبقة استرجاع إضافية (keyword) تضمن ظهور الجداول الجوهرية حتى لو ضعف التطابق الدلالي.
_GLOSSARY: dict[str, list[str]] = {
    "عميل": ["customer", "person"], "عملاء": ["customer", "person"],
    "منتج": ["product"], "منتجات": ["product"],
    "طلب": ["salesorder", "order"], "طلبات": ["salesorder", "order"],
    "بيع": ["sales"], "مبيعات": ["sales"], "شراء": ["purchas"],
    "فاتورة": ["invoice", "salesorder"],
    "موظف": ["employee"], "موظفين": ["employee"],
    "مورد": ["vendor"], "موردين": ["vendor"],
    "مخزون": ["inventory", "stock"],
    "سعر": ["price", "listprice"], "فئة": ["category", "subcategory"],
    "دفع": ["payment", "creditcard"], "عنوان": ["address"],
    "مدينة": ["city", "address"], "دولة": ["country"], "منطقة": ["territory", "region"],
}


def _keyword_candidates(query: str) -> set[str]:
    kws = set()
    for ar, eng_terms in _GLOSSARY.items():
        if ar in query:
            kws.update(eng_terms)
    return kws


def search_schema(query: str, k: int = 8) -> str:
    vectordb = get_vectordb()
    semantic_hits = vectordb.similarity_search(query, k=k)
    result_docs: dict[str, str] = {d.metadata["table"]: d.page_content for d in semantic_hits}

    keywords = _keyword_candidates(query)
    if keywords:
        all_data = vectordb.get()
        for meta, content in zip(all_data.get("metadatas", []), all_data.get("documents", [])):
            table_id = meta["table"]
            if table_id in result_docs:
                continue
            haystack = (table_id + " " + content).lower()
            if any(kw in haystack for kw in keywords):
                result_docs[table_id] = content

    if not result_docs:
        return "لا توجد نتائج، شغّل scripts/index_schema.py أولاً."
    return "\n\n".join(result_docs.values())


def get_table_schema(table_name: str) -> str:
    vectordb = get_vectordb()
    data = vectordb.get(where={"table": table_name})
    docs = data.get("documents", [])
    if docs:
        return docs[0]
    hits = vectordb.similarity_search(table_name, k=1)
    return hits[0].page_content if hits else f"الجدول {table_name} غير موجود في الفهرس."


def list_all_tables() -> list[str]:
    data = get_vectordb().get()
    return sorted({m["table"] for m in data.get("metadatas", [])})
