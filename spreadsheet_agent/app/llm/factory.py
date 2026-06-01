"""Chat LLM factory: OpenAI or Amazon Bedrock via environment."""

from typing import Literal

from langchain_core.language_models.chat_models import BaseChatModel

from spreadsheet_agent.app import config

Role = Literal["router", "answer"]


def get_chat_llm(role: Role = "answer") -> BaseChatModel:
    model = config.ROUTER_MODEL if role == "router" else config.ANSWER_MODEL
    provider = config.LLM_PROVIDER

    if provider == "bedrock":
        from langchain_aws import ChatBedrockConverse

        return ChatBedrockConverse(
            model=model,
            region_name=config.AWS_REGION,
            temperature=0.0,
        )

    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model, temperature=0.0)

    raise ValueError(f"Unsupported LLM_PROVIDER: {provider!r} (use openai or bedrock)")
