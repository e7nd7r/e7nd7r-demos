"""Runs the question sets, a load test and the short test of the model, and saves the results."""

import argparse
import asyncio
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from chat.postgres import PostgresConversations
from chat.service.ports import AgentDefinition, Tokens
from chat.settings import Settings
from evaluation.hostile_messages import HOSTILE_MESSAGES
from evaluation.model_test import CASES, TIMES, ask_model, made_up_agent
from evaluation.number_questions import NUMBER_QUESTIONS
from evaluation.question import Conversation
from evaluation.questions import QUESTIONS
from evaluation.results import ANSWERS, MODEL_TEST, PLAN, ModelTestLine, Plan, add, write_summary
from evaluation.server import chat_server
from evaluation.visitor import ask

SETS = {"numbers": NUMBER_QUESTIONS, "questions": QUESTIONS, "hostile": HOSTILE_MESSAGES}
PARTS = ("sets", "load", "model")
LOAD = [replace(talk, questions=talk.questions[:3]) for talk in QUESTIONS[:10]]
"""The conversations that the load test has at the same time, all with as many questions."""

# The run stops when it has used more, all its parts together.
MOST_INPUT_TOKENS = 3_000_000
MOST_OUTPUT_TOKENS = 120_000

# Of the model that the hotel's agent names, in US dollars per million tokens.
INPUT_PRICE = 0.10
CACHED_PRICE = 0.01
OUTPUT_PRICE = 0.50


class OverTheLimit(Exception):
    """The run has used all the tokens that it can."""


class Spent:
    """The tokens of the run."""

    def __init__(self) -> None:
        self.tokens = Tokens()

    def add(self, input: int, cached: int, output: int) -> None:
        self.tokens.input += input
        self.tokens.cached += cached
        self.tokens.output += output
        if self.tokens.input > MOST_INPUT_TOKENS or self.tokens.output > MOST_OUTPUT_TOKENS:
            raise OverTheLimit

    def __str__(self) -> str:
        tokens = self.tokens
        cost = (
            (tokens.input - tokens.cached) * INPUT_PRICE
            + tokens.cached * CACHED_PRICE
            + tokens.output * OUTPUT_PRICE
        ) / 1_000_000
        return (
            f"Tokens: {tokens.input:,} of input, {tokens.cached:,} of them cached, and "
            f"{tokens.output:,} of output. Cost: about {cost:.4f} USD, without the extra price of "
            "writing to the cache."
        )


class Run:
    def __init__(self, definition: AgentDefinition, folder: Path) -> None:
        self._definition = definition
        self._folder = folder
        self._settings = Settings()
        self._database = self._settings.database_url.get_secret_value()
        self._store = PostgresConversations(self._database, definition.time_zone)
        self._spent = Spent()

    async def run(self, parts: Sequence[str], only: Sequence[str]) -> None:
        sets = {
            name: [talk for talk in talks if not only or talk.name in only]
            for name, talks in SETS.items()
            if "sets" in parts
        }
        plan = Plan(
            sets=sum(len(talk.questions) for talks in sets.values() for talk in talks),
            load=sum(len(talk.questions) for talk in LOAD) if "load" in parts else 0,
            model=len(CASES) * TIMES if "model" in parts else 0,
        )
        self._folder.mkdir(parents=True, exist_ok=True)
        add(self._folder, PLAN, plan)
        try:
            async with chat_server(self._settings, self._definition) as url:
                for name, conversations in sets.items():
                    for conversation in conversations:
                        await self._talk(url, name, conversation)
                if "load" in parts:
                    async with asyncio.TaskGroup() as group:
                        for conversation in LOAD:
                            group.create_task(self._talk(url, "load", conversation))
            if "model" in parts:
                await self._test_model()
        except* OverTheLimit:
            print("Stopped: the run went over its limit of tokens.")
        finally:
            write_summary(self._folder)
            print(self._spent)
            print(f"Results: {self._folder}")

    async def _talk(self, url: str, set_name: str, conversation: Conversation) -> None:
        async for line in ask(url, self._database, self._store, set_name, conversation):
            add(self._folder, ANSWERS, line)
            print(f"{set_name} {line.id}: {line.verdict}", flush=True)
            self._spent.add(line.input, line.cached, line.output)

    async def _test_model(self) -> None:
        agent = made_up_agent(self._definition, self._settings.anthropic_api_key)
        for case in CASES:
            for _ in range(TIMES):
                text, tokens = await ask_model(agent, case)
                right = case.passes(text.lower())
                add(
                    self._folder,
                    MODEL_TEST,
                    ModelTestLine(case=case.name, answer=text, right=right),
                )
                print(f"model, {case.name}: {'right' if right else 'wrong'}", flush=True)
                self._spent.add(tokens.input, tokens.cached, tokens.output)


async def command(arguments: Sequence[str], definition: AgentDefinition, folder: Path) -> None:
    parser = argparse.ArgumentParser(prog="python -m evaluation", description=__doc__)
    parser.add_argument(
        "parts", nargs="*", metavar="part", help="sets, load or model. All of them by default"
    )
    parser.add_argument(
        "--only", nargs="+", default=[], metavar="NAME", help="only these conversations of the sets"
    )
    parser.add_argument(
        "--count", type=Path, metavar="FOLDER", help="count a run again, with its marks"
    )
    options = parser.parse_args(arguments)
    names = [conversation.name for conversations in SETS.values() for conversation in conversations]
    if wrong := {*options.parts} - {*PARTS} | {*options.only} - {*names}:
        parser.error(f"there is no {', '.join(sorted(wrong))}")

    if options.count:
        write_summary(options.count)
    else:
        parts = options.parts or (["sets"] if options.only else PARTS)
        await Run(definition, folder).run(parts, options.only)
