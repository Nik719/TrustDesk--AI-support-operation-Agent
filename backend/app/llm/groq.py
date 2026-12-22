import groq
from pydantic import BaseModel

from app.llm.base import LLMResult, parse, to_llm_error


class GroqClient:
    provider = "groq"

    def __init__(
        self, api_key: str, model: str, timeout: float, base_url: str | None = None
    ) -> None:
        self.model = model
        self.client = groq.Groq(api_key=api_key, timeout=timeout, max_retries=0, base_url=base_url)

    def generate[T: BaseModel](self, *, system: str, user: str, schema: type[T]) -> LLMResult[T]:
        try:
            result = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema.__name__,
                        "strict": True,
                        "schema": schema.model_json_schema(),
                    },
                },
            )
        except Exception as exc:  # the boundary to an outside library
            raise to_llm_error(exc) from exc
        usage = result.usage
        return LLMResult(
            parse(result.choices[0].message.content if result.choices else None, schema),
            usage.prompt_tokens if usage else None,
            usage.completion_tokens if usage else None,
        )
