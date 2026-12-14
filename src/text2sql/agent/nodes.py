import json
import re

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from ..config import settings
from ..logging_config import logger
from .prompts import AGENTIC_SYSTEM_PROMPT, CRITIQUE_PROMPT, REFLECTION_PROMPT, SUMMARY_PROMPT
from .state import AgentState


def _extract_sql(text: str) -> str:
    m = re.search(r"```sql\s*(.*?)```", text, re.S | re.I)
    if m:
        return m.group(1).strip()
    m = re.search(r"```\s*(.*?)```", text, re.S)
    return m.group(1).strip() if m else text.strip()


def _extract_json(text: str) -> dict:
    cleaned = re.sub(r"```json|```", "", text).strip()
    m = re.search(r"\{.*\}", cleaned, re.S)
    raw = m.group(0) if m else cleaned
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"ok": True, "reason": ""}


def _tool_text(raw) -> str:
    """يطبّع مخرجات أداة MCP إلى نص واحد، بغض النظر عن شكلها
    (قد ترجع str، أو list من content blocks، أو dict/list جاهز)."""
    if isinstance(raw, str):
        return raw
    if isinstance(raw, list):
        parts = []
        for item in raw:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(item["text"])
            elif hasattr(item, "text"):
                parts.append(item.text)
            else:
                parts.append(str(item))
        return "".join(parts)
    return json.dumps(raw, default=str)


async def retrieve_schema_node(state: AgentState, tools, llm) -> AgentState:
    logger.info("[retrieve_schema] retrieving schema for question (%d characters)", len(state["question"]))
    raw = await tools["search_schema"].ainvoke({"query": state["question"], "k": 10})
    schema = _tool_text(raw)
    logger.info(f"[retrieve_schema] retrieved {schema.count('Table:')} table(s) (seed)")
    return {**state, "schema_context": schema}


async def generate_sql_node(state: AgentState, tools, llm) -> AgentState:
    """عقدة وكيلية (agentic): النموذج ياخذ مخططاً أولياً (seed) من retrieve_schema،
    ويقدر يستكشف أكثر بنفسه عبر أدوات MCP (search_schema/get_table_schema/list_tables)
    قبل ما يقرر SQL النهائي، بدل ما يكون محصوراً بالاسترجاع الأول فقط."""
    iteration = state.get("iteration", 0) + 1
    seed_context = state.get("schema_context", "")
    feedback = state.get("reflection_feedback") or "(لا يوجد - هذه أول محاولة)"

    tool_list = [tools[name] for name in ("search_schema", "get_table_schema", "list_tables") if name in tools]
    llm_with_tools = llm.bind_tools(tool_list) if tool_list else llm

    user_prompt = (
        f"سؤال المستخدم: {state['question']}\n\n"
        f"مخطط أولي مسترجَع (seed، قد لا يكون كافياً):\n{seed_context}\n\n"
        f"ملاحظات من محاولة سابقة (إن وُجدت): {feedback}"
    )
    messages = [SystemMessage(content=AGENTIC_SYSTEM_PROMPT), HumanMessage(content=user_prompt)]

    tool_trace = []          # للعرض بالواجهة (مختصر)
    discovered_chunks = []   # نص كامل لأي جدول اكتُشف إضافياً، يُدمج لاحقاً في schema_context

    response = None
    for round_i in range(settings.max_tool_calls):
        response = await llm_with_tools.ainvoke(messages)
        if not response.tool_calls:
            break
        messages.append(response)
        for call in response.tool_calls:
            tool = tools.get(call["name"])
            if tool is None:
                result_text = f"ERROR: أداة غير معروفة: {call['name']}"
            else:
                raw = await tool.ainvoke(call["args"])
                result_text = _tool_text(raw)
            logger.info("[generate_sql] tool call round=%d tool=%s", round_i + 1, call["name"])
            tool_trace.append({"tool": call["name"], "args": call["args"], "result": result_text})
            if call["name"] in ("search_schema", "get_table_schema"):
                discovered_chunks.append(result_text)
            messages.append(ToolMessage(content=result_text, tool_call_id=call["id"]))
    else:
        # نفدت جولات الأدوات ولسا يطلب المزيد - نجبره يرد نص نهائي بدون خيار استدعاء أدوات
        response = await llm.ainvoke(messages)

    sql = _extract_sql(response.content)
    logger.info("[generate_sql] iteration=%d tool_calls=%d", iteration, len(tool_trace))

    # دمج أي جداول اكتُشفت أثناء الاستكشاف مع السياق الأساسي، حتى يستفيد منها critique/reflect لاحقاً
    merged_context = seed_context
    if discovered_chunks:
        merged_context = seed_context + "\n\n[استكشاف إضافي أثناء التوليد]\n" + "\n\n".join(discovered_chunks)

    trace_display = "\n".join(
        f"- {t['tool']}({t['args']}) → {t['result'][:200]}{'...' if len(t['result']) > 200 else ''}"
        for t in tool_trace
    )
    prompt_display = user_prompt + (f"\n\n[استدعاءات أدوات إضافية أثناء التوليد]\n{trace_display}" if tool_trace else "")

    history = state.get("history", []) + [
        {
            "iteration": iteration,
            "prompt": prompt_display,
            "sql": sql,
            "result": None,
            "error": None,
            "reflection": None,
            "critique": None,
        }
    ]
    return {**state, "sql_query": sql, "schema_context": merged_context, "iteration": iteration, "history": history}


async def validate_execute_node(state: AgentState, tools, llm) -> AgentState:
    raw = await tools["execute_sql"].ainvoke({"query": state["sql_query"]})
    text = _tool_text(raw)
    history = list(state.get("history", []))

    if text.startswith("ERROR:"):
        logger.warning("[validate_execute] execution failed")
        history[-1]["error"] = text
        return {**state, "is_valid": False, "error": text, "history": history}

    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        err = f"ERROR: تعذّر تفسير نتيجة الأداة كـ JSON: {e}"
        logger.warning("[validate_execute] result was not valid JSON")
        history[-1]["error"] = err
        return {**state, "is_valid": False, "error": err, "history": history}

    logger.info(f"[validate_execute] success, {len(data.get('rows', []))} row(s)")
    history[-1]["result"] = f"{len(data.get('rows', []))} صف مُرجَع"
    return {
        **state,
        "is_valid": True,
        "error": None,
        "columns": data.get("columns", []),
        "rows": data.get("rows", []),
        "history": history,
    }


async def critique_node(state: AgentState, tools, llm) -> AgentState:
    """مراجعة دلالية: هل الاستعلام (رغم نجاح تنفيذه) يعكس فعلاً قصد السؤال؟"""
    prompt = CRITIQUE_PROMPT.format(
        question=state["question"],
        schema=state["schema_context"],
        sql=state["sql_query"],
        rows=state.get("rows", [])[:5],
    )
    response = await llm.ainvoke(prompt)
    verdict = _extract_json(response.content)
    history = list(state.get("history", []))
    reason = verdict.get("reason", "")
    if history:
        history[-1]["critique"] = reason

    if verdict.get("ok", True):
        logger.info("[critique] ok=True")
        return {**state, "history": history}

    logger.warning("[critique] ok=False")
    critique_error = f"مراجعة دلالية: {reason}"
    if history:
        history[-1]["error"] = critique_error
    return {**state, "is_valid": False, "error": critique_error, "history": history}


async def reflect_node(state: AgentState, tools, llm) -> AgentState:
    prompt = REFLECTION_PROMPT.format(
        question=state["question"],
        schema=state["schema_context"],
        sql=state["sql_query"],
        error=state.get("error") or "لا يوجد خطأ تنفيذي، لكن راجع منطقية النتيجة.",
    )
    response = await llm.ainvoke(prompt)
    feedback = response.content.strip()
    logger.info("[reflect] generated feedback")
    history = list(state.get("history", []))
    if history:
        history[-1]["reflection"] = feedback
    return {**state, "reflection_feedback": feedback, "history": history}


async def summarize_node(state: AgentState, tools, llm) -> AgentState:
    if not state.get("is_valid"):
        logger.warning(f"[summarize] giving up after {state.get('iteration')} iteration(s)")
        return {
            **state,
            "final_answer": (
                f"لم أتمكن من الوصول إلى استعلام صحيح بعد {state.get('iteration')} محاولات. "
                f"آخر خطأ: {state.get('error')}"
            ),
        }
    prompt = SUMMARY_PROMPT.format(
        question=state["question"],
        columns=state.get("columns"),
        rows=state.get("rows", [])[:20],
    )
    response = await llm.ainvoke(prompt)
    logger.info("[summarize] done")
    return {**state, "final_answer": response.content.strip()}


def route_after_execution(state: AgentState) -> str:
    """بعد التنفيذ: لو نجح، اذهب للمراجعة الدلالية. لو فشل، عامله كما لو فشلت المراجعة مباشرة."""
    if state.get("is_valid"):
        return "critique"
    return "reflect" if state.get("iteration", 0) < settings.max_reflection_iterations else "summarize"


def route_after_check(state: AgentState) -> str:
    """يُستخدم بعد critique أيضاً بنفس منطق القرار (is_valid + عدد المحاولات)."""
    if state.get("is_valid"):
        return "summarize"
    return "reflect" if state.get("iteration", 0) < settings.max_reflection_iterations else "summarize"
