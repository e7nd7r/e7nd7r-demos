from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """What the server takes from outside.

    The environment wins over the `.env` file, and the file over the defaults written here. The
    server does not start when a value without a default is missing.
    """

    # Without `hide_input_in_errors`, the error about a missing value would show the others.
    model_config = SettingsConfigDict(env_file=".env", hide_input_in_errors=True)

    payload_url: str = "http://localhost:3000"
    # The only one whose pages can call the chat from a browser.
    site_url: str = "http://localhost:3000"
    chat_api_key: SecretStr
    # Secret because it has the password.
    database_url: SecretStr
    anthropic_api_key: SecretStr
    turnstile_url: str = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    turnstile_secret_key: SecretStr
    # Of the hash that is saved in place of a visitor's IP address.
    visitor_key: SecretStr
