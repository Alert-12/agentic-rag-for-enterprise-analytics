from src.config import settings
from src.llm.qwen_client import build_qwen_client


def main() -> None:
    client = build_qwen_client()
    messages = [{"role": "user", "content": "你是谁"}]
    completion = client.chat.completions.create(
        model=settings.qwen_model,
        messages=messages,
        extra_body={"enable_thinking": True},
        stream=True,
    )

    is_answering = False
    print("\n" + "=" * 20 + "思考过程" + "=" * 20)
    for chunk in completion:
        delta = chunk.choices[0].delta
        if hasattr(delta, "reasoning_content") and delta.reasoning_content is not None:
            if not is_answering:
                print(delta.reasoning_content, end="", flush=True)
        if hasattr(delta, "content") and delta.content:
            if not is_answering:
                print("\n" + "=" * 20 + "完整回复" + "=" * 20)
                is_answering = True
            print(delta.content, end="", flush=True)


if __name__ == "__main__":
    main()
