import logging

import httpx

logger = logging.getLogger(__name__)


class Turnstile:
    """Asks Cloudflare whether a token is of a visitor that it accepted."""

    def __init__(self, url: str, secret_key: str) -> None:
        self._url = url
        self._secret_key = secret_key

    async def accepts(self, token: str) -> bool:
        try:
            async with httpx.AsyncClient() as client:
                body = {"secret": self._secret_key, "response": token}
                answer = await client.post(self._url, json=body)
                return answer.json()["success"] is True
        except httpx.HTTPError, ValueError, KeyError:
            logger.exception("Turnstile did not answer")
            return False
