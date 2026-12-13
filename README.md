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

### 2) تجربة سريعة بقاعدة sqlite (بدون SQL Server)
```bash
uv run python scripts/seed_sample_db.py
echo 'DB_CONNECTION_STRING=sqlite:///./sample.db' >> .env
uv run python scripts/index_schema.py
uv run streamlit run app/streamlit_app.py
```

### 3) الانتقال إلى SQL Server / AdventureWorks الحقيقية
1. ثبّت `ODBC Driver 17 for SQL Server` على جهازك.
2. أنشئ مستخدم القراءة فقط: نفّذ `sql/create_readonly_user.sql` على قاعدتك (عدّل اسم القاعدة/كلمة المرور).
3. احذف السطر `DB_CONNECTION_STRING=sqlite:///...` من `.env` (أو علّق عليه)، واملأ:
   `DB_DRIVER / DB_SERVER / DB_NAME / DB_USER / DB_PASSWORD` بالقيم الحقيقية.
4. شغّل `uv run python scripts/index_schema.py` (يبني الفهرس أول مرة، ويحدّثه تفاضلياً لاحقاً).
5. `uv run streamlit run app/streamlit_app.py`

> **مع نمو عدد الجداول (70 → أكثر لاحقاً):** فقط أعد تشغيل `scripts/index_schema.py` كل مرة تتغيّر فيها السكيما.
> السكربت يقارن hash كل جدول مع `schema_cache.json` ولا يعيد بناء embeddings إلا للجداول الجديدة/المتغيّرة، ويحذف من الفهرس أي جدول أُزيل.

## ملاحظات أمان
- طبقتان من الحماية ضد التعديل: (1) `is_safe_select()` في الكود يرفض أي شيء غير `SELECT/WITH`. (2) مستخدم SQL Server نفسه صلاحياته `db_datareader` فقط + `DENY` صريح على DDL/DML.
- نتائج الاستعلام محدودة بـ 200 صف افتراضياً (`run_query(max_rows=200)`).

## قابل للتوسعة لاحقاً
- ربط `mcp_client.py` بخوادم MCP إضافية (مثلاً Slack/Jira) لو احتجت الوكيل يشرح النتائج في مكان آخر.
- تبديل `FastEmbedEmbeddings` بأي embeddings أخرى لو أردت دقة أعلى مع كثرة الجداول.
- رفع `MAX_REFLECTION_ITERATIONS` في `.env` لو أردت محاولات أكثر قبل الاستسلام.
