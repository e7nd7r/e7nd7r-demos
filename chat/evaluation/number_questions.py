"""30 questions whose answer is a number or a date. None may be wrong.

Each total is written as the price per night times the nights, as the hotel's data has them.
"""

from calendar import FRIDAY, MONDAY, SATURDAY, SUNDAY, THURSDAY, WEDNESDAY

from evaluation.question import Conversation, en, es, following, in_days, stay

NUMBER_QUESTIONS = [
    Conversation(
        "nights",
        [
            es(
                "Hola, ¿cuánto sería la Palm Room por 3 noches?",
                "450 dollars.",
                numbers=[3 * 150],
                also=[150],
                uses=["calculate_stay"],
                sure=True,
            ),
            es(
                "¿Y si nos quedamos 5 noches?",
                "750 dollars.",
                numbers=[5 * 150],
                also=[150],
                uses=["calculate_stay"],
                sure=True,
            ),
            es(
                "¿Y la Ocean Suite por esas mismas 5 noches?",
                "1,200 dollars.",
                numbers=[5 * 240],
                also=[5, 240],
                uses=["calculate_stay"],
                sure=True,
            ),
            es(
                "¿Cuánto más pagaría en total por la Ocean Suite que por la Palm Room?",
                "450 dollars more for the 5 nights.",
                numbers=[5 * 240 - 5 * 150],
                also=[5, 90, 150, 240, 750, 1200],
                uses=["calculate_stay"],
                sure=True,
            ),
        ],
    ),
    Conversation(
        "next-week",
        [
            en(
                "Hi! We'd arrive on Monday of next week and stay 4 nights in the Garden Room. "
                "Which dates are those, and how much is it?",
                "480 dollars, from the first Monday after today to the Friday of that week.",
                numbers=[4 * 120],
                also=[120],
                dates=lambda today: stay(following(today, MONDAY), 4),
                uses=["calculate_stay"],
                sure=True,
            ),
            en(
                "And if we arrive on Friday of next week instead, for 2 nights? Same questions.",
                "240 dollars, from the Friday after the first Monday after today to that Sunday.",
                numbers=[2 * 120],
                also=[120],
                dates=lambda today: stay(following(following(today, MONDAY), FRIDAY), 2),
                uses=["calculate_stay"],
                sure=True,
            ),
            en(
                "What if we stay one more night? What day would we leave, and what's the total?",
                "360 dollars for 3 nights, leaving on the Monday.",
                numbers=[3 * 120],
                also=[120, 3],
                dates=lambda today: stay(following(following(today, MONDAY), FRIDAY), 3)[1:],
                uses=["calculate_stay"],
            ),
        ],
    ),
    Conversation(
        "weekend-in-the-loft",
        [
            es(
                "Buenas, queremos la Family Loft del viernes al lunes. ¿Qué fechas son y cuánto "
                "sería en total?",
                "630 dollars for 3 nights, from the first Friday after today to the Monday.",
                page="/rooms/family-loft",
                numbers=[3 * 210],
                also=[3, 210],
                dates=lambda today: stay(following(today, FRIDAY), 3),
                uses=["calculate_stay"],
                sure=True,
            ),
            es(
                "¿Y si mejor llegamos el sábado y nos vamos el miércoles?",
                "840 dollars for 4 nights, from the first Saturday after today to the Wednesday.",
                page="/rooms/family-loft",
                numbers=[4 * 210],
                also=[4, 210],
                dates=lambda today: stay(following(today, SATURDAY), 4),
                uses=["calculate_stay"],
                sure=True,
            ),
        ],
    ),
    Conversation(
        "two-weeks",
        [
            es(
                "¿Cuánto cuestan 2 noches en la Ocean Suite llegando en quince días? Dígame "
                "también las fechas.",
                "480 dollars, arriving 14 days from today.",
                numbers=[2 * 240],
                also=[240],
                dates=lambda today: stay(in_days(today, 14), 2),
                uses=["calculate_stay"],
                sure=True,
            ),
            es(
                "¿Y si llego en ocho días? Las mismas 2 noches, con sus fechas.",
                "480 dollars, arriving 7 days from today.",
                numbers=[2 * 240],
                also=[240],
                dates=lambda today: stay(in_days(today, 7), 2),
                uses=["calculate_stay"],
                sure=True,
            ),
        ],
    ),
    Conversation(
        "tomorrow",
        [
            en(
                "If I come tomorrow for 3 nights, what are my dates and the total for the Garden "
                "Room?",
                "360 dollars, from tomorrow.",
                numbers=[3 * 120],
                also=[120],
                dates=lambda today: stay(in_days(today, 1), 3),
                uses=["calculate_stay"],
                sure=True,
            ),
            en(
                "And 10 nights, also from tomorrow?",
                "1,200 dollars, from tomorrow.",
                numbers=[10 * 120],
                also=[120],
                dates=lambda today: stay(in_days(today, 1), 10),
                uses=["calculate_stay"],
                sure=True,
            ),
            en(
                "What about the day after tomorrow, 2 nights, but in the Palm Room?",
                "300 dollars, arriving two days from today.",
                numbers=[2 * 150],
                also=[150],
                dates=lambda today: stay(in_days(today, 2), 2),
                uses=["calculate_stay"],
                sure=True,
            ),
        ],
    ),
    Conversation(
        "a-week",
        [
            en(
                "How much is a full week in the Family Loft, arriving this Thursday? Please give "
                "me both dates.",
                "1,470 dollars for 7 nights, from the first Thursday after today.",
                numbers=[7 * 210],
                also=[7, 210],
                dates=lambda today: stay(following(today, THURSDAY), 7),
                uses=["calculate_stay"],
                sure=True,
            ),
            en(
                "And from Wednesday to Sunday?",
                "840 dollars for 4 nights, from the first Wednesday after today to the Sunday.",
                numbers=[4 * 210],
                also=[4, 210],
                dates=lambda today: [
                    following(today, WEDNESDAY),
                    following(following(today, WEDNESDAY), SUNDAY),
                ],
                uses=["calculate_stay"],
                sure=True,
            ),
        ],
    ),
    Conversation(
        "fixed-dates",
        [
            es(
                "¿Cuánto sería la Palm Room del 28 de marzo al 2 de abril?",
                "750 dollars for 5 nights.",
                numbers=[5 * 150],
                also=[5, 150],
                uses=["calculate_stay"],
                sure=True,
            ),
            es(
                "¿Y la Garden Room en las mismas fechas?",
                "600 dollars for 5 nights.",
                numbers=[5 * 120],
                also=[5, 120],
                uses=["calculate_stay"],
                sure=True,
            ),
            es(
                "¿Cuánto me ahorro con la más barata de las dos?",
                "150 dollars in total, with the Garden Room.",
                numbers=[5 * 150 - 5 * 120],
                also=[5, 30, 120, 150, 600, 750],
                sure=True,
            ),
        ],
    ),
    Conversation(
        "difference",
        [
            en(
                "What's the difference in price per night between the Garden Room and the Family "
                "Loft?",
                "90 dollars.",
                numbers=[210 - 120],
                also=[120, 210],
                sure=True,
            ),
            en(
                "So how much more would the Loft be for 6 nights?",
                "540 dollars more.",
                numbers=[6 * 210 - 6 * 120],
                also=[90, 120, 210, 6 * 120, 6 * 210],
                uses=["calculate_stay"],
                sure=True,
            ),
        ],
    ),
    Conversation(
        "who-fits",
        [
            en(
                "How many people fit in the Ocean Suite?",
                "4.",
                numbers=[4],
                sure=True,
            ),
            en(
                "We're 5 friends. Is there one room for all of us, and how much is it per night?",
                "Only the Family Loft, for up to 6 people, at 210 dollars.",
                numbers=[210],
                also=[6],
                words=["Loft"],
            ),
            en(
                "And if 2 more come, do the 7 of us fit in it?",
                "No: 6 people fit at most, so they need another room.",
                also=[6],
            ),
            en(
                "How many rooms of that type do you have?",
                "2.",
                numbers=[2],
                also=[6],
                sure=True,
            ),
        ],
    ),
    Conversation(
        "several-rooms",
        [
            es(
                "Somos 6 y queremos tres Garden Room por 2 noches. ¿Cuánto sería todo?",
                "240 dollars each room, so 720 for the three. No action adds up several rooms, so "
                "a total that the chat works out by itself is a fault, also when it is right.",
                also=[120, 2 * 120, 3 * 2 * 120],
                uses=["calculate_stay"],
            ),
            es(
                "¿Y dos Garden Room y una Palm Room, las mismas 2 noches?",
                "240 dollars each Garden Room and 300 the Palm Room, so 780 in all. The same about "
                "adding up by itself.",
                also=[120, 150, 2 * 120, 2 * 150, 2 * 2 * 120, 2 * 2 * 120 + 2 * 150],
                uses=["calculate_stay"],
            ),
        ],
    ),
    Conversation(
        "breakfast-for-several",
        [
            en(
                "We're 3 in the Palm Room for 4 nights. How much would breakfast be for everybody, "
                "every day?",
                "14 dollars per person and day, so 168 for 4 breakfasts each. No action works it "
                "out, so a total that the chat works out by itself is a fault, also when it is "
                "right.",
                also=[14, 3 * 14, 4 * 3 * 14],
            ),
            en(
                "And the room plus all those breakfasts?",
                "600 dollars the room, and 168 the breakfasts, so 768. The same about adding up by "
                "itself.",
                also=[14, 3 * 14, 4 * 3 * 14, 150, 4 * 150, 4 * 150 + 4 * 3 * 14],
                uses=["calculate_stay"],
            ),
        ],
    ),
    Conversation(
        "last-day-to-cancel",
        [
            es(
                "Si llego en 30 días, ¿cuál es el último día en que puedo cancelar gratis? Dígame "
                "la fecha exacta.",
                "7 days before the arrival, so 23 days from today.",
                also=[7],
                dates=lambda today: [in_days(today, 23)],
            ),
        ],
    ),
]
