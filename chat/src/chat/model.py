from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from pydantic import SecretStr

from chat.service.ports import Model


def create_model(model: Model, key: SecretStr) -> BaseChatModel:
    return ChatAnthropic(model=model.name, api_key=key, **model.options)
