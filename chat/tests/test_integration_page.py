from pathlib import Path

from chat.main import agent


def test_the_integration_page_lists_every_action_and_tool() -> None:
    page = (Path(__file__).parents[1] / "INTEGRATION.md").read_text()

    missing = [
        name
        for name in [*(action.name for action in agent.actions), "resolve_date"]
        if f"`{name}`" not in page
    ]
    assert missing == []
