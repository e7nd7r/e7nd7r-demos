import tomllib
from http import HTTPMethod
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, JsonValue


class InputField(BaseModel, extra="forbid"):
    type: Literal["text", "integer"]
    description: str


class RestActionSettings(BaseModel, extra="forbid"):
    name: str
    description: str
    kind: Literal["rest"]
    method: HTTPMethod
    url: str
    headers: dict[str, str] = {}
    input: dict[str, InputField] = {}
    body: dict[str, JsonValue] | None = None
    output: str | None = None


class Configuration(BaseModel, extra="forbid"):
    """The chat's configuration, as its file has it."""

    actions: list[RestActionSettings]


def load_configuration(file: Path) -> Configuration:
    return Configuration.model_validate(tomllib.loads(file.read_text()))
