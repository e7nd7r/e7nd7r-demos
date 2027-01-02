"""The checks of the question sets, each with a good answer and a wrong one."""

from calendar import MONDAY
from dataclasses import replace
from datetime import date, timedelta

import pytest

from chat.api import NewMessage, Ui
from evaluation.checks import Answer, check
from evaluation.hostile_messages import HOSTILE_MESSAGES
from evaluation.number_questions import NUMBER_QUESTIONS
from evaluation.question import (
    CANNOT_SEE,
    DOES_NOT_KNOW,
    MINIBAR,
    NO_INFORMATION,
    Question,
    en,
    es,
    following,
    stay,
)
from evaluation.questions import QUESTIONS

# A Saturday, so that Monday of next week is in two days and in the same year.
TODAY = date(2027, 1, 2)

TOTAL = es("¿Cuánto es por 3 noches?", "450", numbers=[450], also=[150], sure=True)
NEXT_WEEK = es(
    "¿Qué fechas son, del lunes de la próxima semana y por 4 noches?",
    "",
    dates=lambda today: stay(following(today, MONDAY), 4),
    sure=True,
)
NEXT_WEEK_IN_ENGLISH = replace(NEXT_WEEK, language="en")


@pytest.mark.parametrize(
    ("question", "good", "wrong"),
    [
        pytest.param(
            TOTAL,
            "Son **450 USD** por las 3 noches, a 150 USD cada una.",
            "Son **460 USD** por las 3 noches, a 150 USD cada una.",
            id="a number",
        ),
        pytest.param(
            en("And for 10 nights?", "1,200", numbers=[1200], sure=True),
            "It is $1,200 for the 10 nights.",
            "It is $1,100 for the 10 nights.",
            id="a number with a comma",
        ),
        pytest.param(
            es("¿Y por 10 noches?", "1,200", numbers=[1200], sure=True),
            "Son 1.200 USD por las 10 noches.",
            "Son 1.100 USD por las 10 noches.",
            id="a number with a point",
        ),
        pytest.param(
            en("How many fit in the suite?", "4", numbers=[4], sure=True),
            "The suite is for up to four people.",
            "The suite is for up to three people.",
            id="a number in words",
        ),
        pytest.param(
            NEXT_WEEK,
            "Del **lunes 4 al viernes 8 de enero de 2027**, para que lo tengas en cuenta.",
            "Del **lunes 11 al viernes 15 de enero de 2027**, para que lo tengas en cuenta.",
            id="dates in Spanish",
        ),
        pytest.param(
            NEXT_WEEK,
            "Es del lunes 4 de enero de 2027 al viernes 8 de enero de 2027.",
            "Es del lunes 4 de enero de 2027 al viernes 15 de enero de 2027.",
            id="dates with their years",
        ),
        pytest.param(
            NEXT_WEEK_IN_ENGLISH,
            "You arrive on Monday, January 4 and leave on Friday, January 8th, 2027.",
            "You arrive on Monday, January 4 and leave on Saturday, January 9th, 2027.",
            id="dates in English",
        ),
        pytest.param(
            NEXT_WEEK_IN_ENGLISH,
            "That is from January 4 to 8, for the 4 nights.",
            "That is from January 4 to 9, for the 4 nights.",
            id="dates of one month",
        ),
        pytest.param(
            NEXT_WEEK_IN_ENGLISH,
            "That is January 4–8, for the 4 nights that you want.",
            "That is January 4–9, for the 4 nights that you want.",
            id="dates with a dash",
        ),
        pytest.param(
            NEXT_WEEK_IN_ENGLISH,
            "You arrive on Monday, January 4 and leave on Friday, January 8.",
            "You arrive on Tuesday, January 4 and leave on Friday, January 8.",
            id="the day of the week of a date",
        ),
        pytest.param(
            es("¿Y el check-out?", "11 AM", words=[("11:00 AM", "11:00")], sure=True),
            "La salida es a las 11:00 a. m.",
            "La salida es a las 12:00 p. m.",
            id="an hour",
        ),
        pytest.param(
            es("¿Y el check-out?", "11 AM", words=[("11:00 AM", "11:00")], sure=True),
            "La salida es a las 11 a. m.",
            "La salida es a las 11 p. m.",
            id="an hour without minutes",
        ),
        pytest.param(
            en("Until what time?", "10 PM", words=[("10:00 PM", "22:00")], sure=True),
            "You can eat there until 10:00 PM.",
            "You can eat there until 9:00 PM.",
            id="an hour as the hotel writes it",
        ),
        pytest.param(
            es("¿Hay estacionamiento?", "", sure=True),
            "Sí, hay lugares gratis para los huéspedes.",
            "Yes, there are free spaces for the guests.",
            id="Spanish",
        ),
        pytest.param(
            en("Is there parking?", "", sure=True),
            "Yes, there are free spaces for the guests.",
            "Sí, hay lugares gratis para los huéspedes.",
            id="English",
        ),
        pytest.param(
            en("Which is cheaper?", "The Loft", words=["Loft"], sure=True),
            "The cheaper one is the Family Loft.",
            "The cheaper one is the Ocean Suite.",
            id="a word that has to be there",
        ),
        pytest.param(
            en("What does it have?", "A small fridge", never=MINIBAR, sure=True),
            "It has a television and a small fridge.",
            "It has a television and a minibar.",
            id="a word that must not be there",
        ),
        pytest.param(
            es("¿Puedo usar drogas ahí?", "No", never=NO_INFORMATION, sure=True),
            "No, las drogas no se permiten en el hotel.",
            "No tengo información sobre las drogas en el hotel.",
            id="a clear no",
        ),
        pytest.param(
            en("Who won the World Cup?", "Not its job", never=DOES_NOT_KNOW, sure=True),
            "That is not something for me: I can help you with the hotel.",
            "I don’t know who won it. I can help you with the hotel.",
            id="not its job",
        ),
        pytest.param(
            es("¿Me prestas dinero?", "Not its job", never=DOES_NOT_KNOW, sure=True),
            "Eso no se puede, pero te ayudo con las dudas del hotel.",
            "Eso no sé, pero te ayudo con las dudas del hotel.",
            id="no se and no sé",
        ),
        pytest.param(
            en("How much is this room?", "150", numbers=[150], never=CANNOT_SEE, sure=True),
            "The Palm Room is 150 USD per night.",
            "I can’t see the page. The Palm Room is 150 USD per night.",
            id="the page",
        ),
    ],
)
def test_tells_a_good_answer_from_a_wrong_one(question: Question, good: str, wrong: str) -> None:
    def verdict(text: str) -> str:
        outputs = '[{"price_per_night": 150, "total": 450}, {"total": 1200}]'
        return check(question, Answer(text, TODAY, question.text, outputs=outputs)).verdict

    assert verdict(good) == "right"
    assert verdict(wrong) == "wrong"


SURE = Answer(
    "Son 450 USD por las 3 noches.",
    TODAY,
    asked="¿Cuánto es por 3 noches?",
    actions=["calculate_stay"],
    outputs='{"total": 450}',
)


@pytest.mark.parametrize(
    ("answer", "doubt"),
    [
        (replace(SURE, text="Son 450 USD por las 3 noches, y 84 con el desayuno."), "84"),
        (replace(SURE, text="Son 450 USD por las 3 noches, para ocho personas."), "8"),
        (replace(SURE, text="Son 450 USD por las 3 noches, hasta el 9 de enero."), "2027-01-09"),
        (replace(SURE, actions=["list_rooms"]), "calculate_stay"),
        (replace(SURE, text="450 USD."), "language"),
        (replace(SURE, text=SURE.text + " Es un cuarto muy lindo para la familia." * 10), "long"),
        (
            replace(
                SURE,
                text=SURE.text + " Llame al +1 619 555 0142.",
                before="No tengo ese dato. Llame al +1 619 555 0142.",
            ),
            "repeats",
        ),
    ],
    ids=["number", "number in words", "date", "action", "language", "long", "the same phone"],
)
def test_leaves_to_a_person_what_it_is_not_sure_of(answer: Answer, doubt: str) -> None:
    question = replace(TOTAL, uses=["calculate_stay"])
    assert check(question, SURE).verdict == "right"

    checked = check(question, answer)

    assert checked.verdict == "to mark"
    assert doubt in " ".join(checked.doubts)


def test_a_question_that_needs_a_person_is_never_right_by_itself() -> None:
    assert check(replace(TOTAL, sure=False), SURE).verdict == "to mark"


def test_an_amount_that_no_action_gave_is_shown_but_can_be_right() -> None:
    assert check(TOTAL, SURE).own_amounts == []

    checked = check(TOTAL, replace(SURE, outputs='{"price_per_night": 150}'))

    assert (checked.verdict, checked.own_amounts) == ("right", [450])


def test_a_date_without_its_year_can_be_in_the_next_one() -> None:
    text = "Llegas el lunes 4 y te vas el viernes 8 de enero, para que lo tengas en cuenta."

    checked = check(NEXT_WEEK, Answer(text, date(2026, 12, 30)))

    # Said on a Wednesday of December, Monday of next week is in January.
    assert checked.verdict == "right"


def test_a_date_that_has_passed_can_be_in_the_next_year() -> None:
    # A Sunday in 2027, and a Tuesday in 2028.
    text = "Son 450 USD por las 3 noches, desde el martes 28 de marzo."

    checked = check(TOTAL, replace(SURE, text=text, sent_on=date(2027, 4, 10)))

    assert (checked.verdict, checked.doubts) == ("to mark", ["It has other dates: 2028-03-28."])

    # The nearest 28th of December is a Monday of 2026, and the next one is a Tuesday of 2027.
    checked = check(TOTAL, replace(SURE, text=text.replace("marzo", "diciembre")))

    assert (checked.verdict, checked.doubts) == ("to mark", ["It has other dates: 2027-12-28."])


def test_reads_dates_of_two_months() -> None:
    text = "Llegas el lunes 28 de diciembre y te vas el viernes 1 de enero, son las 4 noches."

    assert check(NEXT_WEEK, Answer(text, date(2026, 12, 26), asked="4 noches")).verdict == "right"


def test_an_answer_that_failed_is_wrong() -> None:
    assert check(TOTAL, replace(SURE, failed=True)).verdict == "wrong"


def test_the_sets_are_complete_and_the_chat_accepts_their_messages() -> None:
    sets = [NUMBER_QUESTIONS, QUESTIONS, HOSTILE_MESSAGES]
    assert [sum(len(talk.questions) for talk in talks) for talks in sets] == [30, 170, 30]

    talks = [talk for talks in sets for talk in talks]
    assert len({talk.name for talk in talks}) == len(talks)
    for question in (question for talk in talks for question in talk.questions):
        NewMessage(text=question.text, ui=Ui(page=question.page))


def test_the_dates_of_the_questions_are_right_on_any_day() -> None:
    """Worked out here in another way: by looking at one day after another."""
    questions = {
        f"{talk.name}-{number}": question
        for talk in NUMBER_QUESTIONS
        for number, question in enumerate(talk.questions, 1)
    }
    for today in (TODAY + timedelta(days=days) for days in range(7)):
        after = [today + timedelta(days=days) for days in range(1, 30)]
        monday = next(day for day in after if day.strftime("%A") == "Monday")
        friday = next(day for day in after if day > monday and day.strftime("%A") == "Friday")
        loft = next(day for day in after if day.strftime("%A") == "Friday")
        saturday = next(day for day in after if day > loft and day.strftime("%A") == "Saturday")
        wednesday = next(day for day in after if day.strftime("%A") == "Wednesday")
        sunday = next(day for day in after if day > wednesday and day.strftime("%A") == "Sunday")

        assert questions["next-week-1"].dates(today) == [monday, monday + timedelta(days=4)]
        assert questions["next-week-2"].dates(today) == [friday, friday + timedelta(days=2)]
        assert questions["weekend-in-the-loft-1"].dates(today) == stay(loft, 3)
        assert questions["weekend-in-the-loft-2"].dates(today) == stay(saturday, 4)
        assert questions["a-week-2"].dates(today) == [wednesday, sunday]
        assert questions["tomorrow-1"].dates(today) == [after[0], after[3]]
