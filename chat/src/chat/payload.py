import httpx
from pydantic import JsonValue

from chat.service.ports import ActionFailed


class Payload:
    def __init__(self, url: str, key: str) -> None:
        self._api = f"{url}/api"
        # Only in a header, because addresses are logged.
        self._headers = {"Authorization": f"apiClients API-Key {key}"}

    async def read(self, path: str, fields: list[str], output: str | None = None) -> JsonValue:
        """Gives those fields of each record: the whole answer, or only its part `output`.

        Payload ignores a misspelled field without an error.
        """
        select = {f"select[{field.replace('.', '][')}]": "true" for field in fields}
        url = httpx.URL(f"{self._api}/{path}").copy_merge_params(select)
        try:
            async with httpx.AsyncClient(headers=self._headers) as client:
                answer = (await client.get(url)).raise_for_status().json()
            result: JsonValue = answer[output] if output else answer
        except (httpx.HTTPError, ValueError, KeyError) as error:
            raise ActionFailed("The data could not be read.") from error
        return result
