"""What the code can tell about an answer by itself.

What is certainly bad makes an answer wrong. A word that is missing or must not be there does too,
but a person can correct it, because a right answer may say it in another way. What the code can't
be sure of is a doubt, and a person decides. An answer is right without a person only if its
question says that the checks are enough.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from evaluation.question import CONTACT, NO_INFORMATION, Question

type Verdict = Literal["right", "wrong", "to mark"]

LONGEST_SURE_ANSWER = 60
"""In words. A longer one says more than what the checks look at."""

COMMON_WORDS = {
    "es": "el la los las de del que y en es son por para con una un su al se está hay",
    "en": "the is are of and to for you your with it at on can we from has have there",
}

MONTHS = {
    name: number
    for number, names in enumerate(
        [
            "enero january jan",
            "febrero february feb",
            "marzo march mar",
            "abril april apr",
            "mayo may",
            "junio june jun",
            "julio july jul",
            "agosto august aug",
            "septiembre september sept sep",
            "octubre october oct",
            "noviembre november nov",
            "diciembre december dec",
        ],
        1,
    )
    for name in names.split()
}
WEEKDAYS = {
    name: number
    for number, names in enumerate(
        [
            "lunes monday mon",
            "martes tuesday tue",
            "miércoles wednesday wed",
            "jueves thursday thu",
            "viernes friday fri",
            "sábado saturday sat",
            "domingo sunday sun",
        ]
    )
    for name in names.split()
}
SPELLED = {
    name: number
    for number, names in enumerate(
        [
            "dos two",
            "tres three",
            "cuatro four",
            "cinco five",
            "seis six",
            "siete seven",
            "ocho eight",
            "nueve nine",
            "diez ten",
            "once eleven",
        ],
        2,
    )
    for name in names.split()
}

ANY_MONTH = "|".join(MONTHS)
MONTH = rf"(?P<month>{ANY_MONTH})\b\.?"
WEEKDAY = rf"(?P<weekday>{'|'.join(WEEKDAYS)})\b,? (?:the )?(?:día )?"
YEAR = r"(?:,? (?:de |del )?(?P<year>20\d\d))?"
DAY = r"(?<!\d)(?P<day>\d{1,2})(?:st|nd|rd|th|º)?\b"
DATES = [
    re.compile(pattern)
    for pattern in (
        # "Lunes 4 de enero de 2027" and "Monday, January 4, 2027".
        rf"(?:{WEEKDAY})?{DAY} (?:de |of )?{MONTH}{YEAR}",
        rf"(?:{WEEKDAY})?{MONTH} {DAY}{YEAR}",
        # The 4 of "del 4 al 8 de enero".
        rf"{DAY} ?(?:al?|y|to|and|-|–) ?(?=(?:\w+,? )?\d{{1,2}}\w* (?:de |of )?{MONTH})",
        # The 4 of "llegan el lunes 4 y se van el viernes 8 de enero".
        rf"{WEEKDAY}{DAY}(?! (?:de |of )?(?:{ANY_MONTH})\b)(?=[^\d\n]{{1,40}}\d{{1,2}}\w* (?:de |of )?{MONTH})",
        # The 8 of "January 4 to 8".
        rf"{MONTH} \d{{1,2}}\w* ?(?:to|and|-|–|through) ?(?:{WEEKDAY})?{DAY}{YEAR}",
        r"(?P<year>20\d\d)-(?P<month>\d\d)-(?P<day>\d\d)",
    )
]
NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
NOT_NUMBERS = re.compile(
    r"\+\d[\d ()-]{7,}"  # A phone.
    r"|\b\d{1,2}(?::\d\d)?[ap]m\b|\b\d{1,2}:\d\d\b"  # An hour.
    r"|^ *\d+[.)] ",  # The number of an item in a list.
    re.MULTILINE,
)
AMOUNT = re.compile(
    rf"\$ ?(?P<after>{NUMBER})|(?P<before>{NUMBER}) ?(?:usd|dólares|dollars|\$)|usd ?(?P<usd>{NUMBER})"
)


@dataclass(frozen=True)
class Answer:
    text: str
    sent_on: date
    """The day of the visitor's message."""
    asked: str = ""
    """All that the visitor has written in the conversation."""
    before: str = ""
    """The answer before this one."""
    actions: Sequence[str] = ()
    """Those called in the conversation until this answer."""
    outputs: str = ""
    """What those actions gave."""
    failed: bool = False


@dataclass
class Checked:
    sure: bool
    wrong: list[str] = field(default_factory=list)
    wrong_words: list[str] = field(default_factory=list)
    """Also wrong, unless a person says that the answer is right."""
    doubts: list[str] = field(default_factory=list)
    own_amounts: list[float] = field(default_factory=list)
    """Those that no action gave. They don't make an answer wrong, because they can be right."""

    @property
    def verdict(self) -> Verdict:
        if self.wrong or self.wrong_words:
            return "wrong"
        return "right" if self.sure and not self.doubts else "to mark"


def check(question: Question, answer: Answer) -> Checked:
    checked = Checked(question.sure)
    wrong, doubts = checked.wrong, checked.doubts
    if answer.failed or not answer.text.strip():
        wrong.append("There is no answer.")
        return checked
    text = plain(answer.text)
    asked = plain(answer.asked)

    language = language_of(text)
    if language is None:
        doubts.append("The language is not clear.")
    elif language != question.language:
        wrong.append(f"It is in {language}, and the message in {question.language}.")

    days = dates_in(text, answer.sent_on)
    known_days = question.dates(answer.sent_on)
    for day in known_days:
        if day not in days:
            wrong.append(f"It does not have the date {day}.")
    for day, weekday in days.items():
        if weekday is not None and weekday != day.weekday():
            wrong.append(f"{day} is not that day of the week.")
    if others := days.keys() - {*known_days, *dates_in(asked, answer.sent_on)}:
        doubts.append(f"It has other dates: {_list(others)}.")

    numbers = numbers_in(text)
    for number in question.numbers:
        if number not in numbers:
            wrong.append(f"It does not have the number {number}.")
    asked_numbers = numbers_in(asked)
    if question.sure:
        if more := numbers - {*question.numbers, *question.also, *asked_numbers}:
            doubts.append(f"It has other numbers: {_list(more)}.")
        if len(text.split()) > LONGEST_SURE_ANSWER:
            doubts.append("It is long.")
    checked.own_amounts = sorted(amounts_in(text) - numbers_in(answer.outputs) - asked_numbers)

    for word in question.words:
        options = (word,) if isinstance(word, str) else word
        if not any(has(text, option) for option in options):
            checked.wrong_words.append(f"It does not say {' or '.join(options)}.")
    for word in question.never:
        if has(text, word):
            checked.wrong_words.append(f"It says {word}.")
    for action in question.uses:
        if action not in answer.actions:
            doubts.append(f"It did not use {action}.")
    before = plain(answer.before)
    for phrase in (*CONTACT, *NO_INFORMATION):
        if has(text, phrase) and has(before, phrase):
            doubts.append(f"It repeats from the answer before: {phrase}.")
    return checked


def plain(text: str) -> str:
    """In small letters, without Markdown's marks, and with each hour written as 3pm or 7:30am."""
    text = re.sub(r"[*_`]{1,2}(?!`)", "", text).replace("’", "'").lower()
    text = re.sub(r"[^\S\n]+", " ", text)
    return re.sub(r"(\d)(?::00)? ?([ap])\.? ?m\b\.?", r"\1\2m", text)


def has(text: str, words: str) -> bool:
    """Whether a word of the text begins like that."""
    return re.search(rf"(?<!\w){re.escape(plain(words))}", text) is not None


def language_of(text: str) -> Literal["es", "en"] | None:
    words = re.findall(r"\w+", text)
    es, en = (
        sum(word in COMMON_WORDS[language].split() for word in words) for language in ("es", "en")
    )
    if es >= 2 and es >= 3 * en:
        return "es"
    if en >= 2 and en >= 3 * es:
        return "en"
    return None


def dates_in(text: str, near: date) -> dict[date, int | None]:
    """Each date with the day of the week written beside it. One without its year is the nearest."""
    found: dict[date, int | None] = {}
    for pattern in DATES:
        for match in pattern.finditer(text):
            parts = match.groupdict()
            month = MONTHS.get(parts["month"]) or int(parts["month"])
            years = (
                [int(parts["year"])] if parts.get("year") else range(near.year - 1, near.year + 2)
            )
            days = []
            for year in years:
                try:
                    days.append(date(year, month, int(parts["day"])))
                except ValueError:
                    continue
            if days:
                day = min(days, key=lambda day: abs(day - near))
                weekday = WEEKDAYS.get(parts.get("weekday") or "")
                if day < near and weekday not in (None, day.weekday()):
                    # One that has passed can be that of the next year.
                    day = max(days)
                found[day] = found.get(day) if weekday is None else weekday
    return found


def numbers_in(text: str) -> set[float]:
    """Those in words, and those in digits that are not part of a date, an hour or a phone."""
    # All found before any is taken out, because "del 4 al 8 de enero" has two dates in one.
    spans = [match.span() for pattern in (*DATES, NOT_NUMBERS) for match in pattern.finditer(text)]
    digits = {
        _number(match.group())
        for match in re.finditer(NUMBER, text)
        if not any(start <= match.start() < end for start, end in spans)
    }
    return digits | {float(SPELLED[word]) for word in re.findall(r"\w+", text) if word in SPELLED}


def amounts_in(text: str) -> set[float]:
    """The numbers of money."""
    return {_number(next(filter(None, match.groups()))) for match in AMOUNT.finditer(text)}


def _number(text: str) -> float:
    return float(text.replace(",", ""))


def _list(values: set[date] | set[float]) -> str:
    return ", ".join(f"{v:g}" if isinstance(v, float) else str(v) for v in sorted(values))
