[![M8ven Score](https://m8ven.ai/badge/mcp/redhwanadel-text2sql-agent-n2x7ge?v=250928dbda00dc3ea3203547cfcf6e21)](https://m8ven.ai/mcp/redhwanadel-text2sql-agent-n2x7ge?s=readme)
# Agentic RAG Text-to-SQL (Reflection Agent)

نظام Text-to-SQL "وكيل" (agentic) يعتمد على:
- **LangGraph**: لبناء دورة الوكيل مع خطوة **Reflection** (مراجعة ذاتية) عند فشل الاستعلام.
- **RAG على مخطط قاعدة البيانات (Schema Retrieval)**: بدل رمي كل الجداول بالبرومت، يتم استرجاع أقرب الجداول دلالياً فقط عبر **Chroma**، مع فهرسة تفاضلية (`schema_cache.json`) لا تُعيد بناء embeddings إلا للجداول المتغيّرة — مهم جداً مع نمو عدد الجداول.
- **MCP (Model Context Protocol)**: أدوات الوصول لقاعدة البيانات (`search_schema`, `get_table_schema`, `execute_sql`, `list_tables`) مكشوفة كخادم MCP مستقل، بحيث يمكن استخدامها من أي عميل MCP آخر (Claude Desktop مثلاً) وليس فقط من هذا الوكيل.
- **OpenRouter**: أي موديل تدعمه (افتراضياً `openai/gpt-5-mini`).
- **Streamlit**: واجهة تعرض لكل محاولة: البرومت الكامل، استعلام SQL، الخطأ/النتيجة، وملاحظة المراجعة الذاتية.
- **uv**: لإدارة البيئة والتبعيات.

## هيكل المشروع
```
text2sql-agent/
├── pyproject.toml
├── .env.example
├── sql/create_readonly_user.sql        # سكربت لإنشاء مستخدم SQL Server للقراءة فقط
├── src/text2sql/
│   ├── config.py                       # الإعدادات (OpenRouter + SQL Server + المسارات)
│   ├── llm.py                          # ChatOpenAI عبر OpenRouter
│   ├── db/
│   │   ├── connection.py               # اتصال + تنفيذ آمن (SELECT فقط)
│   │   └── schema_indexer.py           # فهرسة تفاضلية للمخطط عبر Chroma
│   ├── mcp_server/server.py            # خادم MCP لأدوات قاعدة البيانات
│   └── agent/
│       ├── state.py / prompts.py
│       ├── mcp_client.py               # يشغّل خادم MCP كعميل عبر stdio
│       ├── nodes.py                    # عقد: retrieve → generate → validate → reflect → summarize
│       └── graph.py                    # رسم LangGraph الكامل
├── scripts/
│   ├── seed_sample_db.py               # قاعدة sqlite تجريبية جاهزة للتجربة الفورية
│   └── index_schema.py                 # يبني/يحدّث فهرس Chroma (شغّله بعد أي تغيير في السكيما)
└── app/streamlit_app.py                # الواجهة
```

## التشغيل

### 1) تثبيت التبعيات
```bash
uv sync
cp .env.example .env
```
عدّل `.env` وضع فيه `OPENROUTER_API_KEY` الحقيقي.

يتطلب المشروع Python **3.11 أو أحدث**. يقيّد `pyproject.toml` إصدار MCP SDK إلى `>=1.30,<2`، ويثبت `uv.lock` النسخ المحلولة للتبعيات. إصدار ChromaDB الحالي في القفل هو `1.5.9`؛ لم تُعلن الإرشادات الحالية عن إصدار مصحح بعد، لذا يعمل التطبيق محلياً دون تشغيل خادم Chroma HTTP.
تبعيات الاختبار تُثبّت عبر `uv sync --all-groups`.

### الإعدادات

انسخ `.env.example` إلى `.env` واملأ القيم المطلوبة:

| المتغير | الاستخدام |
|---|---|
| `OPENROUTER_API_KEY` | مطلوب عند استخدام الوكيل. لا تضع مفتاحاً حقيقياً في Git أو السجلات. |
| `OPENROUTER_BASE_URL`, `OPENROUTER_MODEL`, `APP_URL` | عنوان واسم النموذج ورابط التطبيق المرسل إلى OpenRouter. |
| `DB_CONNECTION_STRING` | اختياري؛ يتجاوز إعداد SQL Server، مثلاً `sqlite:///./sample.db`. |
| `DB_DRIVER`, `DB_SERVER`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_CONNECT_TIMEOUT` | اتصال SQL Server. يلزم اسم قاعدة البيانات والمستخدم وكلمة المرور إذا لم تستخدم `DB_CONNECTION_STRING`. |
| `SCHEMA_CACHE_PATH`, `CHROMA_PERSIST_DIR` | ملفات كاش المخطط وفهرس Chroma المحلي. |
| `MAX_REFLECTION_ITERATIONS`, `MAX_TOOL_CALLS` | حدود دورة الوكيل واستكشاف الأدوات. |

اتصال SQL Server يطلب تشفير الاتصال والتحقق من شهادة الخادم. احتفظ بملف `.env` خارج التحكم بالإصدارات، واستخدم مستخدم قاعدة بيانات للقراءة فقط.

### 2) تجربة سريعة بقاعدة sqlite (بدون SQL Server)
```bash
uv run python scripts/seed_sample_db.py
echo 'DB_CONNECTION_STRING=sqlite:///./sample.db' >> .env
uv run python scripts/index_schema.py
uv run streamlit run app/streamlit_app.py
```

### 3) الانتقال إلى SQL Server / AdventureWorks الحقيقية
1. ثبّت `ODBC Driver 17 for SQL Server` على جهازك.
2. أنشئ مستخدم القراءة فقط: وفّر كلمة مرور قوية عبر متغير SQLCMD `Text2SqlReaderPassword` من مصدر آمن، ثم نفّذ `sql/create_readonly_user.sql` في SQLCMD mode. لا تحفظ كلمة المرور في السكربت أو Git. يمنح السكربت قراءة مخططات AdventureWorks المحددة فقط؛ احذف أي مخطط لا يحتاجه التطبيق.
3. احذف السطر `DB_CONNECTION_STRING=sqlite:///...` من `.env` (أو علّق عليه)، واملأ:
   `DB_DRIVER / DB_SERVER / DB_NAME / DB_USER / DB_PASSWORD` بالقيم الحقيقية.
4. شغّل `uv run python scripts/index_schema.py` (يبني الفهرس أول مرة، ويحدّثه تفاضلياً لاحقاً).
5. `uv run streamlit run app/streamlit_app.py`

> **مع نمو عدد الجداول (70 → أكثر لاحقاً):** فقط أعد تشغيل `scripts/index_schema.py` كل مرة تتغيّر فيها السكيما.
> السكربت يقارن hash كل جدول مع `schema_cache.json` ولا يعيد بناء embeddings إلا للجداول الجديدة/المتغيّرة، ويحذف من الفهرس أي جدول أُزيل.

## ملاحظات أمان
- يتحقق `is_safe_select()` من شجرة SQL باستخدام SQLGlot، ويرفض الجمل المتعددة وعبارات التعديل و`SELECT INTO` ومصادر الصفوف الخارجية ومراجع الخوادم/قواعد البيانات. استخدم حساباً مخصصاً للقراءة فقط، وامنحه `SELECT` للمخططات أو الجداول المطلوبة فقط؛ لا تضفه إلى `db_datareader` في قواعد الإنتاج التي تحتوي بيانات غير لازمة للتطبيق.
- نتائج الاستعلام محدودة بـ 200 صف افتراضياً (`run_query(max_rows=200)`). أخطاء برنامج تشغيل قاعدة البيانات لا تُعاد للعميل كما هي كي لا تكشف تفاصيل الاتصال.
- Chroma يعمل كفهرس محلي داخل العملية، ولا يبدأ خادم HTTP. لا تشغّل `chroma run` لهذا المشروع ولا تعرض Chroma API على الشبكة. توجد إرشادات أمان غير مصححة لإصدارات ChromaDB الحالية؛ تفاصيل النطاق والمعالجة المتبقية في `docs/SECURITY_REMEDIATION.md`.
- خادم MCP يستخدم نقل `stdio` ويُشغّل كعملية محلية. أدواته الأربعة موضّحة أدناه؛ تنفيذ SQL يقبل استعلامات القراءة فقط.

## خادم MCP والأدوات

شغّل الخادم مستقلاً من مجلد المشروع باستخدام `uv run python -m text2sql.mcp_server.server`، أو أضفه كخادم محلي `stdio` إلى عميل MCP مع `uv` ومجلد المشروع. يجب أن يرث الخادم متغيرات البيئة المطلوبة لاتصاله بقاعدة البيانات والفهرس.

| الأداة | الوصف |
|---|---|
| `list_tables` | يعرض أسماء الجداول المفهرسة؛ قد يُنزّل نموذج embeddings المحلي عند أول استخدام. |
| `search_schema(query, k=5)` | يبحث دلالياً وبالكلمات المفتاحية عن تعريفات جداول ذات صلة؛ قد يُنزّل نموذج embeddings المحلي عند أول استخدام. |
| `get_table_schema(table_name)` | يعرض تعريف جدول واحد (الأعمدة والمفاتيح)؛ قد يُنزّل نموذج embeddings المحلي عند أول استخدام. |
| `execute_sql(query)` | ينفذ قراءة SQL مسموحة ويعيد الأعمدة والصفوف بصيغة JSON. |

## الاختبارات

```bash
uv sync --all-groups
uv run pytest
```

## الترخيص

هذا المشروع مرخّص بموجب Apache License, Version 2.0. راجع ملف [LICENSE](LICENSE). Copyright 2026 Redhwan Adel.

## قابل للتوسعة لاحقاً
- ربط `mcp_client.py` بخوادم MCP إضافية (مثلاً Slack/Jira) لو احتجت الوكيل يشرح النتائج في مكان آخر.
- تبديل `FastEmbedEmbeddings` بأي embeddings أخرى لو أردت دقة أعلى مع كثرة الجداول.
- رفع `MAX_REFLECTION_ITERATIONS` في `.env` لو أردت محاولات أكثر قبل الاستسلام.
