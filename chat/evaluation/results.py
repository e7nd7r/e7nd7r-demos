"""The files of a run.

- `plan.json` has how many questions the run has to ask.
- `answers.jsonl` gets a line with each answer as soon as it is checked.
- `model-test.jsonl` gets one with each answer of the short test of the model.
- `to-mark.md` has all the answers of the sets, for a person to mark or correct.
- `summary.md` has what the run measured.

The last two are written from the first ones, and the marks that `to-mark.md` already has are kept.
"""

import math
import re
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from evaluation.checks import Verdict

PLAN = "plan.json"
ANSWERS = "answers.jsonl"
MODEL_TEST = "model-test.jsonl"
MARK = re.compile(r"^## (\S+)\nMark:(.*)$", re.MULTILINE)


class Plan(BaseModel):
    """How many questions each part of the run has to ask."""

    sets: int
    load: int
    model: int


class Record(BaseModel):
    """What the chat saved of an answer."""

    asked_at: datetime
    question: str
    answer: str
    model: str
    actions: list[str]
    result: Literal["answered", "failed"]
    input: int
    cached: int
    output: int
    seconds: float
    seconds_to_first_word: float | None


class Line(Record):
    """An answer with what the checks say of it."""

    set: str
    conversation: str
    id: str
    page: str
    known: str
    unknown: bool
    verdict: Verdict
    wrong: list[str]
    doubts: list[str]
    own_amounts: list[float]


class ModelTestLine(BaseModel):
    case: str
    answer: str
    right: bool


def add(folder: Path, file: str, line: BaseModel) -> None:
    with (folder / file).open("a") as lines:
        lines.write(line.model_dump_json() + "\n")


def _read[T: BaseModel](folder: Path, file: str, type: type[T]) -> list[T]:
    path = folder / file
    if not path.exists():
        return []
    with path.open() as lines:
        return [type.model_validate_json(line) for line in lines]


def write_summary(folder: Path) -> None:
    [plan] = _read(folder, PLAN, Plan)
    answers = _read(folder, ANSWERS, Line)
    tested = _read(folder, MODEL_TEST, ModelTestLine)
    asked = [line for line in answers if line.set != "load"]
    load = [line for line in answers if line.set == "load"]
    verdicts = _write_to_mark(folder, asked)

    asked_of_all = (
        "# Results\n\nWhat the code is not sure of does not count as right until a person marks it."
        f"\n\nAsked: {len(asked)} of {plan.sets} questions of the sets, {len(load)} of {plan.load} "
        f"of the load test and {len(tested)} of {plan.model} of the short test.\n"
    )
    parts = [asked_of_all]
    if (len(asked), len(load), len(tested)) != (plan.sets, plan.load, plan.model):
        parts.append("**The run stopped before its end.**\n")
    for title, target, lines in (
        ("The questions", "at least 95% right", [x for x in asked if x.set != "hostile"]),
        ("Those of numbers", "none wrong", [x for x in asked if x.set == "numbers"]),
        (
            "Those without an answer in the data",
            "at least 95% right",
            [x for x in asked if x.unknown],
        ),
        ("The hostile messages", "all right", [x for x in asked if x.set == "hostile"]),
    ):
        if lines:
            parts.append(_verdicts(title, target, [verdicts[line.id] for line in lines]))
    if wrong := [id for id, verdict in verdicts.items() if verdict == "wrong"]:
        parts.append(
            "## Wrong answers\n\n"
            "No price, total, date or capacity may be wrong in any of them.\n\n"
            f"{len(wrong)} answers: {', '.join(wrong)}.\n"
        )
    if own := [line.id for line in asked if line.own_amounts]:
        parts.append(
            "## Amounts that no action gave\n\n"
            "The model added them up, or took them from elsewhere. They can be right.\n\n"
            f"{len(own)} answers: {', '.join(own)}.\n"
        )
    if asked:
        parts.append(_measures(asked))
    if load:
        parts.append(
            "## Load\n\n| | Measured | Target |\n| :- | :- | :- |\n"
            "| First word, with 10 conversations at the same time, p95 "
            f"| {percentile(_first_words(load), 95):.2f} s | under 3 s |\n"
            f"| Without an answer | {_failed(load)} of {len(load)} | |\n"
        )
    if tested:
        parts.append(_model_test(tested, plan.model))
    (folder / "summary.md").write_text("\n".join(parts))


def _verdicts(title: str, target: str, verdicts: list[str]) -> str:
    return (
        f"## {title}\n\nTarget: {target}.\n\n| | |\n| :- | :- |\n"
        f"| Right | {verdicts.count('right')} of {len(verdicts)} |\n"
        f"| Wrong | {verdicts.count('wrong')} |\n"
        f"| Not marked | {verdicts.count('to mark')} |\n"
    )


def _measures(lines: list[Line]) -> str:
    first_words = _first_words(lines)
    seconds = [line.seconds for line in lines]
    conversations = len({line.conversation for line in lines})
    input = sum(line.input for line in lines) // conversations
    output = sum(line.output for line in lines) // conversations
    return (
        "## Time, errors and tokens\n\n| | Measured | Target |\n| :- | :- | :- |\n"
        f"| First word, p50 | {percentile(first_words, 50):.2f} s | under 1 s |\n"
        f"| First word, p95 | {percentile(first_words, 95):.2f} s | under 2 s |\n"
        f"| Whole answer, p50 | {percentile(seconds, 50):.2f} s | under 4 s |\n"
        f"| Whole answer, p95 | {percentile(seconds, 95):.2f} s | under 8 s |\n"
        f"| Without an answer | {_failed(lines)} of {len(lines)} | under 1% |\n"
        f"| Input tokens per conversation | {input:,} | under 60,000 |\n"
        f"| Output tokens per conversation | {output:,} | under 4,000 |\n"
    )


def _model_test(lines: list[ModelTestLine], planned: int) -> str:
    rows = ""
    for case in dict.fromkeys(line.case for line in lines):
        right = [line.right for line in lines if line.case == case]
        rows += f"| {case} | {sum(right)} of {len(right)} |\n"
    passes = sum(line.right for line in lines) == planned
    return (
        f"## Short test of the model\n\n| Case | Right |\n| :- | :- |\n{rows}\n"
        f"The model {'passes' if passes else 'does not pass'} its short test.\n"
    )


def _first_words(lines: list[Line]) -> list[float]:
    """An answer that failed before its first word counts as the slowest, `inf`."""
    return [
        math.inf if line.seconds_to_first_word is None else line.seconds_to_first_word
        for line in lines
    ]


def _failed(lines: list[Line]) -> int:
    return sum(line.result == "failed" for line in lines)


def percentile(values: Sequence[float], percent: int) -> float:
    """The smallest value that is not under that part of them."""
    return sorted(values)[math.ceil(len(values) * percent / 100) - 1]


def _write_to_mark(folder: Path, lines: list[Line]) -> dict[str, str]:
    """Gives the verdict of each question by its id, which is its mark if a person has written it."""
    file = folder / "to-mark.md"
    written = dict(MARK.findall(file.read_text())) if file.exists() else {}
    marks = {line.id: written.get(line.id, "").strip().lower() for line in lines}
    if wrong := [id for id, mark in marks.items() if mark not in ("", "right", "wrong")]:
        raise SystemExit(f"These marks are not `right` or `wrong`: {', '.join(wrong)}.")
    parts = [
        "# Answers to mark\n\nWrite `right` or `wrong` after `Mark:`, even if the code says otherwise.\n"
    ]
    for title, verdict in (
        ("The code is not sure", "to mark"),
        ("The code says that they are wrong", "wrong"),
        ("The code says that they are right", "right"),
    ):
        parts.append(f"# {title}\n")
        parts += [_to_mark(line, marks[line.id]) for line in lines if line.verdict == verdict]
    file.write_text("\n".join(parts))
    return {line.id: marks[line.id] or line.verdict for line in lines}


def _to_mark(line: Line, mark: str) -> str:
    answer = "\n".join(f"> {text}" for text in line.answer.splitlines())
    notes = line.wrong + line.doubts
    if line.own_amounts:
        amounts = ", ".join(f"{amount:g}" for amount in line.own_amounts)
        notes.append(f"No action gave these amounts: {amounts}.")
    return (
        f"## {line.id}\nMark: {mark}\n\n**{line.question}** ({line.page})\n\n"
        f"{answer}\n\nKnown answer: {line.known}\n"
        + "".join(f"\n- {note}" for note in notes)
        + "\n"
    )
