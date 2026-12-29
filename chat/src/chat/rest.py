import re
from dataclasses import dataclass, field
from urllib.parse import quote

import httpx
from pydantic import BaseModel, JsonValue

from chat.service.ports import ActionFailed

# A value of the input, in the URL or in the body.
FIELD = re.compile(r"\{(\w+)\}")


@dataclass
class RestAction:
    """An action that calls a REST API."""

    name: str
    description: str
    input: type[BaseModel]
    method: str
    url: str
    # Out of the text that Python shows for an action, because they carry the key.
    headers: dict[str, str] = field(repr=False)
    body: dict[str, JsonValue] | None
    output: str | None

    async def run(self, input: dict[str, JsonValue]) -> JsonValue:
        url = _fill_url(self.url, input)
        body = _fill_body(self.body, input)
        try:
            async with httpx.AsyncClient() as client:
                response = await client.request(self.method, url, headers=self.headers, json=body)
        except httpx.HTTPError as error:
            raise ActionFailed("The service did not answer.") from error
        if not response.is_success:
            raise ActionFailed(f"The service answered with the error {response.status_code}.")
        try:
            answer: JsonValue = response.json()
        except ValueError as error:
            raise ActionFailed("The service's answer is not JSON.") from error
        if self.output is None:
            return answer
        if not isinstance(answer, dict) or self.output not in answer:
            raise ActionFailed(f"The service's answer has no {self.output}.")
        return answer[self.output]


def _fill_url(url: str, input: dict[str, JsonValue]) -> str:
    path = url.partition("?")[0]
    for name in FIELD.findall(path):
        # In a path these mean another address, and encoding doesn't change them.
        if input[name] in ("", ".", ".."):
            raise ActionFailed(f"The value of {name} is not valid.")
    return FIELD.sub(lambda match: quote(str(input[match[1]]), safe=""), url)


def _fill_body(body: JsonValue, input: dict[str, JsonValue]) -> JsonValue:
    if isinstance(body, dict):
        return {name: _fill_body(value, input) for name, value in body.items()}
    if isinstance(body, list):
        return [_fill_body(value, input) for value in body]
    if not isinstance(body, str):
        return body
    # A value alone keeps its type: "{people}" becomes 3, and not "3".
    if alone := FIELD.fullmatch(body):
        return input[alone[1]]
    return FIELD.sub(lambda match: str(input[match[1]]), body)
