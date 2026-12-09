import asyncio

import pandas as pd
import streamlit as st

from text2sql.agent.graph import build_graph
from text2sql.agent.mcp_client import get_mcp_tools
from text2sql.llm import get_llm
from text2sql.logging_config import LOG_FILE

st.set_page_config(page_title="Agentic Text-to-SQL", layout="wide")


@st.cache_resource(show_spinner="جاري تشغيل خادم MCP وربط الأدوات...")
def init_graph():
    tools = asyncio.run(get_mcp_tools())
    return build_graph(tools, get_llm())


st.title("🧠 Agentic RAG Text-to-SQL")
st.caption("LangGraph + MCP + Reflection Agent (تنفيذي + دلالي) + Chroma Schema Retrieval + OpenRouter")

graph = init_graph()

question = st.text_input(
    "اكتب سؤالك بلغة طبيعية:",
    placeholder="من هو العميل الذي اشترى أكبر عدد من المنتجات؟",
)
run = st.button("تشغيل", type="primary")

if run and question.strip():
    with st.spinner("الوكيل يفكر وينفذ..."):
        result = asyncio.run(
            graph.ainvoke({"question": question, "iteration": 0, "history": []})
        )

    st.subheader("🔁 محاولات الوكيل (Reflection)")
    hist = result.get("history", [])
    for step in hist:
        with st.expander(f"المحاولة #{step['iteration']}", expanded=(step is hist[-1])):
            st.markdown("**البرومت المُرسل للنموذج:**")
            st.code(step["prompt"], language="markdown")
            st.markdown("**استعلام SQL المُولّد:**")
            st.code(step["sql"], language="sql")
            if step.get("error"):
                st.error(step["error"])
            if step.get("result"):
                st.success(step["result"])
            if step.get("critique"):
                st.warning(f"🔍 المراجعة الدلالية: {step['critique']}")
            if step.get("reflection"):
                st.info(f"🪞 ملاحظة المراجعة الذاتية: {step['reflection']}")

    st.subheader("✅ الاستعلام النهائي")
    st.code(result.get("sql_query", ""), language="sql")

    if result.get("is_valid"):
        st.subheader("📊 النتيجة")
        df = pd.DataFrame(result.get("rows", []), columns=result.get("columns", []))
        st.dataframe(df, use_container_width=True)

    st.subheader("💬 الإجابة")
    st.write(result.get("final_answer", ""))

    with st.expander("🪵 السجلات (آخر 60 سطر) + الحالة الخام (Debug)"):
        st.markdown("**آخر سطور من ملف السجل:**")
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                lines = f.readlines()[-60:]
            st.code("".join(lines) or "لا يوجد سجل بعد.", language="text")
        except FileNotFoundError:
            st.info("لا يوجد ملف سجل بعد.")
        st.markdown("**الحالة الخام (raw state) لهذا التشغيل:**")
        st.json({k: v for k, v in result.items() if k != "history"})
