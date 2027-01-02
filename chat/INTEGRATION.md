# What the chat receives and what it can do

## What the browser sends

To the chat's server, only while the chat window is open:

- The conversation's id, a random UUID that the window makes and keeps in the browser's `localStorage`. Whoever has it can read the conversation.
- With each message, its text, of at most 2,000 characters, and the path of the page where the visitor is, such as `/rooms`.
- With the message that starts a conversation, a token of Cloudflare Turnstile.

The server saves the text and the page with the date and time. The model receives the whole conversation, with the page and the date of each message.

To tell visitors apart, the server saves a keyed hash of their IP address, and never the address itself.

Before a conversation starts, the window loads Turnstile's script from `challenges.cloudflare.com`, which checks that the visitor is not a bot. The server asks Cloudflare whether the token is good, and sends nothing else about the visitor.

## What the server keeps

Each conversation, and a record of each question: its answer, how long it took, its tokens, the model, the actions and the result. Both are deleted 30 days after the conversation started. The tokens of each month are added up apart, without anything about the visitors.

## What the site gives to the window

The address of the chat's server, the page where the visitor is, Turnstile's site key, and what to show when a conversation reaches its limit of messages: here, a link to the reservation form, and the hotel's phone and e-mail.

## The pages that it can open

None: the chat never takes the visitor to another page.

## The functions of the site that it can run

None.

## The actions that the model can run

They only read, and their data comes from the site's content. The visitor's browser can't run them.

| Action | What it gives |
| :- | :- |
| `general_information` | What the hotel is, its address, phone and e-mail, and the hours of check-in and check-out |
| `policies` | The rules about cancellations, pets and children |
| `frequent_questions` | The frequent questions and their answers |
| `services` | The services, with their schedules and prices |
| `list_rooms` | The types of room, with their prices, capacity, beds, amenities and included services |
| `calculate_stay` | The price of a stay in each room, the difference with the cheapest, and whether the people fit |
| `list_places` | Beaches, restaurants and activities nearby |

It also has a tool of its own, `resolve_date`, which turns a date such as "next Friday" into an exact one.
