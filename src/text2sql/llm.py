from langchain_openai import ChatOpenAI

from .config import settings


def get_llm(temperature: float = 0.0) -> ChatOpenAI:
    if not settings.openrouter_api_key:
        raise ValueError("OPENROUTER_API_KEY is required to use the language model.")
    return ChatOpenAI(
        model=settings.openrouter_model,
        base_url=settings.openrouter_base_url,
        api_key=settings.openrouter_api_key,
        temperature=temperature,
        default_headers={
            "HTTP-Referer": settings.app_url,
            "X-Title": "Agentic Text2SQL",
        },
    )
