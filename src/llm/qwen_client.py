from openai import OpenAI

from src.config import settings


def build_qwen_client() -> OpenAI:
    settings.validate()
    return OpenAI(
        api_key=settings.qwen_api_key,
        base_url=settings.qwen_base_url,
        timeout=settings.qwen_timeout_seconds,
    )


def simple_chat(user_message: str, system_message: str | None = None) -> str:
    client = build_qwen_client()
    messages = []
    if system_message:
        messages.append({"role": "system", "content": system_message})
    messages.append({"role": "user", "content": user_message})

    completion = client.chat.completions.create(
        model=settings.qwen_model,
        messages=messages,
        extra_body={"enable_thinking": settings.qwen_enable_thinking},
    )
    return completion.choices[0].message.content or ""
