from functools import partial

from langgraph.graph import END, START, StateGraph

from .nodes import (
    critique_node,
    generate_sql_node,
    reflect_node,
    retrieve_schema_node,
    route_after_check,
    route_after_execution,
    summarize_node,
    validate_execute_node,
)
from .state import AgentState


def build_graph(tools, llm):
    g = StateGraph(AgentState)
    g.add_node("retrieve_schema", partial(retrieve_schema_node, tools=tools, llm=llm))
    g.add_node("generate_sql", partial(generate_sql_node, tools=tools, llm=llm))
    g.add_node("validate_execute", partial(validate_execute_node, tools=tools, llm=llm))
    g.add_node("critique", partial(critique_node, tools=tools, llm=llm))
    g.add_node("reflect", partial(reflect_node, tools=tools, llm=llm))
    g.add_node("summarize", partial(summarize_node, tools=tools, llm=llm))

    g.add_edge(START, "retrieve_schema")
    g.add_edge("retrieve_schema", "generate_sql")
    g.add_edge("generate_sql", "validate_execute")

    # بعد التنفيذ: نجاح -> مراجعة دلالية (critique) | فشل -> reflect أو summarize مباشرة
    g.add_conditional_edges(
        "validate_execute",
        route_after_execution,
        {"critique": "critique", "reflect": "reflect", "summarize": "summarize"},
    )
    # بعد المراجعة الدلالية: تمّت الموافقة -> summarize | رُفضت -> reflect أو summarize (نفاد المحاولات)
    g.add_conditional_edges(
        "critique",
        route_after_check,
        {"reflect": "reflect", "summarize": "summarize"},
    )
    g.add_edge("reflect", "generate_sql")
    g.add_edge("summarize", END)
    return g.compile()
