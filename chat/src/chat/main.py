import os

from fastapi import FastAPI

from chat.hotel import hotel_agent
from chat.payload import Payload

agent = hotel_agent(Payload(os.environ["PAYLOAD_URL"], os.environ["CHAT_API_KEY"]))
app = FastAPI()


@app.get("/health")
def health() -> dict[str, str]:
    """Tells the container's health check that the server is accepting requests."""
    return {"status": "ok"}
