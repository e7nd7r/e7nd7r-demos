import tomllib
from pathlib import Path
from typing import Annotated, Self

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Text = Annotated[str, Field(pattern=r"\S")]


class Document(BaseModel):
    """A text for the model, made of some fields of the client's content."""

    model_config = ConfigDict(extra="forbid")

    id: Text
    title: Text
    summary: Text
    source: Text
    list: Text | None = None
    fields: Annotated[dict[Text, Text], Field(min_length=1)]


class Client(BaseModel):
    """All that is particular to one client. The rest of the code works for any."""

    model_config = ConfigDict(extra="forbid")

    documents: Annotated[list[Document], Field(min_length=1)]

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        ids = [document.id for document in self.documents]
        if len(ids) != len(set(ids)):
            raise ValueError("two documents have the same id")
        return self


class Environment(BaseSettings):
    # Otherwise the error about a missing variable shows the values of the others, the key included.
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    client_file: Path
    payload_url: AnyHttpUrl
    chat_api_key: Annotated[SecretStr, Field(min_length=1)]


def load_client(file: Path) -> Client:
    return Client.model_validate(tomllib.loads(file.read_text()))
