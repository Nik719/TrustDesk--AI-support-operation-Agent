from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app.config import get_settings
from app.llm.base import LLMClient
from app.llm.mock import RuleMock


@lru_cache
def get_llm() -> LLMClient:
    settings = get_settings()
    # Import an SDK only when it is used. They are slow to load.
    match settings.llm_provider:
        case "gemini":
            from app.llm.gemini import GeminiClient

            key = settings.gemini_api_key.get_secret_value()
            return GeminiClient(key, settings.gemini_model, settings.llm_timeout_seconds)
        case "groq":
            from app.llm.groq import GroqClient

            key = settings.groq_api_key.get_secret_value()
            return GroqClient(key, settings.groq_model, settings.llm_timeout_seconds)
        case "mock":
            return RuleMock()


LLMDep = Annotated[LLMClient, Depends(get_llm)]
