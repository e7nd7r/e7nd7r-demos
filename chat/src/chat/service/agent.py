"""The loop of the model and its actions."""

import json
from collections.abc import AsyncIterator
from datetime import date
from typing import Annotated, Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import BaseTool, StructuredTool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import InjectedState, ToolNode, tools_condition
from langgraph.prebuilt.tool_node import ToolInvocationError

from chat.service.dates import RelativeDate, resolve_date
from chat.service.ports import (
    Action,
    ActionCall,
    ActionFailed,
    ActionResult,
    AssistantMessage,
    Message,
    MessageDetails,
    Tokens,
    UserMessage,
)

FAILED = "(This answer failed.)"
"""What the model gets in place of the answer that a message never got."""


class State(MessagesState):
    today: date
    """The date from which a relative date counts, unless the model gives another."""


class Agent:
    def __init__(self, model: BaseChatModel, instructions: str, actions: list[Action[Any]]) -> None:
        tools = [*[_tool(action) for action in actions], _date_tool()]
        model_with_tools = model.bind_tools(tools)

        async def call_model(state: State) -> dict[str, list[AIMessage]]:
            prompt = [SystemMessage(instructions), *state["messages"]]
            return {"messages": [await model_with_tools.ainvoke(prompt)]}

        graph = StateGraph(State)
        graph.add_node("model", call_model)
        graph.add_node("tools", ToolNode(tools, handle_tool_errors=_reason))
        graph.add_edge(START, "model")
        graph.add_conditional_edges("model", tools_condition)
        graph.add_edge("tools", "model")
        self._graph = graph.compile()

    async def answer(
        self, conversation: list[Message], today: date
    ) -> AsyncIterator[str | Tokens | Message]:
        """Gives each piece of text as the model writes it, and each message once it is complete.

        The tokens that a message took come right before it.
        """
        state = State(messages=_prompt(conversation), today=today)
        async for part in self._graph.astream(
            state, stream_mode=["messages", "updates"], version="v2"
        ):
            if part["type"] == "messages":
                chunk, _ = part["data"]
                if isinstance(chunk, AIMessageChunk) and chunk.text:
                    yield chunk.text
            elif part["type"] == "updates":
                for update in part["data"].values():
                    for message in update["messages"]:
                        if isinstance(message, AIMessage):
                            yield _tokens(message)
                        yield _from_langchain(message)


def _tool(action: Action[Any]) -> BaseTool:
    async def run(**values: Any) -> str:
        output = await action.run(action.input(**values))
        # As text, because LangChain takes some lists of objects for parts of a message.
        return json.dumps(output, ensure_ascii=False)

    return StructuredTool.from_function(
        coroutine=run,
        name=action.name,
        description=action.description,
        args_schema=action.input,
    )


def _date_tool() -> BaseTool:
    # LangGraph gives it `today`, which the model does not see.
    async def run(today: Annotated[date, InjectedState("today")], **values: Any) -> str:
        return json.dumps(resolve_date(RelativeDate(**values), today))

    return StructuredTool.from_function(
        coroutine=run,
        name="resolve_date",
        description="The exact date, and its weekday, of a weekday or of a number of days or weeks "
        "from a starting date. Give either `weekday` or `days`.",
        args_schema=RelativeDate,
    )


def _reason(error: ActionFailed | ToolInvocationError) -> str:
    """Tells the model why an action failed. LangGraph ends the answer with any other error."""
    return str(error)


def _prompt(conversation: list[Message]) -> list[AnyMessage]:
    messages: list[AnyMessage] = []
    for message in conversation:
        # Claude refuses a system message that is followed by one of the user.
        if isinstance(message, UserMessage) and messages and messages[-1].type == "system":
            messages.append(AIMessage(FAILED))
        messages.append(_to_langchain(message))
    return messages


def _to_langchain(message: Message) -> AnyMessage:
    match message:
        case AssistantMessage():
            calls = [
                {"type": "tool_call", "id": call.id, "name": call.name, "args": call.input}
                for call in message.calls
            ]
            return AIMessage(message.text, tool_calls=calls)
        case ActionResult():
            return ToolMessage(message.output, tool_call_id=message.call)
        case UserMessage():
            return HumanMessage(message.text)
        case MessageDetails():
            sent_at = message.sent_at.strftime("%A %Y-%m-%d %H:%M")
            return SystemMessage(
                f"The visitor's message was sent on {sent_at}, from the page {message.page}."
            )


def _tokens(message: AIMessage) -> Tokens:
    if message.usage_metadata is None:
        raise ValueError("The model did not say how many tokens it used")
    return Tokens(
        input=message.usage_metadata["input_tokens"],
        cached=message.usage_metadata.get("input_token_details", {}).get("cache_read") or 0,
        output=message.usage_metadata["output_tokens"],
    )


def _from_langchain(message: AnyMessage) -> Message:
    if isinstance(message, ToolMessage):
        return ActionResult(call=message.tool_call_id, output=message.text)
    assert isinstance(message, AIMessage)
    calls = [
        ActionCall(id=call["id"] or "", name=call["name"], input=call["args"])
        for call in message.tool_calls
    ]
    return AssistantMessage(text=message.text, calls=calls)
