import importlib

import pytest

from chat import main


@pytest.mark.parametrize("name", ["PAYLOAD_URL", "CHAT_API_KEY"])
def test_does_not_start_when_the_environment_lacks_a_value(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.delenv(name)

    with pytest.raises(KeyError) as error:
        importlib.reload(main)

    # Only the name, so the error never shows the key.
    assert error.value.args == (name,)
