from typing import Any, Dict, List, Optional, TypedDict


class HistoryStep(TypedDict):
    iteration: int
    prompt: str
    sql: str
    result: Optional[str]
    error: Optional[str]
    reflection: Optional[str]
    critique: Optional[str]


class AgentState(TypedDict, total=False):
    question: str
    schema_context: str
    sql_query: str
    columns: List[str]
    rows: List[Dict[str, Any]]
    error: Optional[str]
    is_valid: bool
    iteration: int
    reflection_feedback: str
    history: List[HistoryStep]
    final_answer: str
