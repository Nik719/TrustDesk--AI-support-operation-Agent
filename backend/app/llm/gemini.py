from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.llm.base import LLMResult, parse, to_llm_error


class GeminiClient:
    provider = "gemini"

    def __init__(
        self, api_key: str, model: str, timeout: float, base_url: str | None = None
    ) -> None:
        self.model, self.timeout = model, timeout
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                base_url=base_url,
                # The SDK's default is 5 attempts, which burns a small daily quota.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def generate[T: BaseModel](self, *, system: str, user: str, schema: type[T]) -> LLMResult[T]:
        try:
            # Any, because the SDK's return type also covers streaming, which isn't used here
            result: Any = self.client.interactions.create(
                model=self.model,
                system_instruction=system,
                input=user,
                stream=False,
                store=False,  # interactions are kept by default
                generation_config={"temperature": 0},
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema.model_json_schema(),
                },
                timeout=self.timeout,
            )
        except Exception as exc:  # the boundary to an outside library
            raise to_llm_error(exc) from exc
        usage = result.usage
        return LLMResult(
            parse(result.output_text, schema),
            usage.total_input_tokens if usage else None,
            usage.total_output_tokens if usage else None,
        )
