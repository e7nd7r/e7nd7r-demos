"""Makes the parts of the chat that its configuration declares."""

import json
import re
from collections.abc import Mapping
from typing import Any

from pydantic import Field, create_model

from chat.config import Configuration, RestActionSettings
from chat.rest import FIELD, RestAction
from chat.service.ports import Action

_TYPES = {"text": str, "integer": int}


def build_actions(configuration: Configuration, environment: Mapping[str, str]) -> list[Action]:
    return [_rest_action(settings, environment) for settings in configuration.actions]


def _rest_action(settings: RestActionSettings, environment: Mapping[str, str]) -> RestAction:
    fields: dict[str, Any] = {
        name: (_TYPES[field.type], Field(description=field.description))
        for name, field in settings.input.items()
    }
    url = _with_environment(settings.url, environment)
    for field in FIELD.findall(url + json.dumps(settings.body)):
        if field not in fields:
            raise ValueError(f"the input of {settings.name} has no field {field}")
    return RestAction(
        name=settings.name,
        description=settings.description,
        input=create_model(settings.name, **fields),
        method=settings.method,
        url=url,
        headers={
            name: _with_environment(value, environment) for name, value in settings.headers.items()
        },
        body=settings.body,
        output=settings.output,
    )


def _with_environment(text: str, environment: Mapping[str, str]) -> str:
    """Puts the variables of the environment in the place of each `${NAME}`."""

    def value(match: re.Match[str]) -> str:
        if match[1] not in environment:
            raise ValueError(f"the environment has no {match[1]}")
        return environment[match[1]]

    return re.sub(r"\$\{(\w+)\}", value, text)
