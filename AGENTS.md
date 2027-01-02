# Commands

The site is in `site/`, the chat window that it imports in `chat-window/`, and the chat's server in `chat/`. Run the `pnpm` commands in `site/`, the `uv` ones in `chat/`, and the `docker compose` ones from any folder of the repository.

## What a fresh clone needs first

Docker, Node 24.22.3 or a later 24, and `uv`, which installs Python and the chat's packages by itself. Then, in `site/`:

```
corepack enable pnpm
cp .env.example .env
pnpm install
pnpm exec playwright install chromium
```

## Check

Everything that CI runs. For the site and the chat window: format, lint, build, types, migrations and tests. Ports 3000, 3200 and 8100 must be free.

```
docker compose up -d --wait db
pnpm check
```

For the chat: format, lint, types, imports and tests. The tests need the site, with its content as it was created, and the chat's database. If they aren't at ports 3000 and 5432, set `PAYLOAD_URL` and `DATABASE_URL` to their addresses. No test needs a real key for the model.

```
docker compose up -d --wait --build site
docker compose run --rm dbmate
uv run ruff format --check
uv run ruff check
uv run mypy
uv run lint-imports
uv run pytest
```

Only some of the site's tests, after `pnpm migrate`:

```
pnpm test:int tests/int/api.int.spec.ts
pnpm test:e2e tests/e2e/frontend.e2e.spec.ts
pnpm test:e2e -g "homepage"
```

## Build

```
pnpm build
```

## Run

The site is at http://localhost:3000, its admin panel at http://localhost:3000/admin, and the chat at http://localhost:8000. The site works without the chat.

While changing the code:

```
docker compose up -d --wait db
pnpm migrate
pnpm dev
```

The chat takes its settings from `chat/.env`, which git ignores, and a variable of the environment wins over it. Make it once, with `cp .env.example .env` in `chat/`. To get answers, put there a key of Claude's API, in `ANTHROPIC_API_KEY`.

```
docker compose up -d --wait db
docker compose run --rm dbmate
uv run uvicorn chat.main:app --reload --timeout-graceful-shutdown 1
```

As it is now, all in containers:

```
docker compose up -d --wait --build
docker compose down
```

`docker compose run --rm dbmate` brings the chat's database up to date, and creates it if it is missing. To change its tables, add a file to `chat/migrations/`.

After changing a collection or a global: `pnpm generate:types`, and create the first migration again instead of adding another, because the one that adds the content must stay the last:

1. In `src/migrations/`, delete `*_create_schema.ts` and `*_create_schema.json`.
2. `pnpm payload migrate:create create_schema`.
3. Give the two new files the old name, and make `index.ts` match, with the content last.

A database made before that change has to be created again, which deletes what was edited in it. The photos go with it:

```
docker compose down --volumes
rm -rf site/media
```

## Measure the chat

The command in `chat/evaluation/` asks the real model 200 questions and 30 hostile messages with known answers, has 10 conversations at the same time, and gives the model a short test. It starts a chat of its own, so only the site, with its content as it was created, and the chat's database have to be running, as for the tests. The rest of its settings are those of the chat, with a real key in `ANTHROPIC_API_KEY`. In `chat/`:

```
uv run python -m evaluation
```

It prints the tokens and their approximate cost, and stops by itself at 3 million tokens of input or 120,000 of output. It looks at them after each answer, and those still on their way when it stops are not in what it prints. The tokens count for the month, except for those of the short test. Only a part of it, or some conversations of the sets:

```
uv run python -m evaluation load model
uv run python -m evaluation --only nights typos
```

The results are in a new folder of `chat/evaluation/results/`, which git ignores, and each answer is saved as it comes. `to-mark.md` has those that the code isn't sure of, then those that it says are wrong, and then those that it says are right. A person marks the first ones, and can correct the others. This counts the marks in `summary.md`, without the model:

```
uv run python -m evaluation --count evaluation/results/2027-01-31-180000
```

## A throwaway copy

It has its own database and photos, at http://localhost:3001, and its chat, at http://localhost:8001:

```
SITE_PORT=3001 CHAT_PORT=8001 DB_PORT=5433 docker compose -p site-copy up -d --wait --build
```

To delete it with its data:

```
docker compose -p site-copy down --volumes --rmi local
```
