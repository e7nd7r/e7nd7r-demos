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

Everything that CI runs. For the site and the chat window: format, lint, build, types, migrations and tests. Port 3000 must be free.

```
docker compose up -d --wait db
pnpm check
```

For the chat: format, lint, types, imports and tests. The tests need the site, with its content as it was created. If it isn't at port 3000, set `PAYLOAD_URL` to its address.

```
docker compose up -d --wait --build site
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

The chat:

```
uv run --env-file .env.example uvicorn chat.main:app --reload
```

As it is now, all in containers:

```
docker compose up -d --wait --build
docker compose down
```

A database made before the chat existed has none for it. This adds it and keeps the rest: `docker compose run --rm dbmate create`.

After changing a collection or a global: `pnpm generate:types`, and create the first migration again instead of adding another, because the one that adds the content must stay the last:

1. In `src/migrations/`, delete `*_create_schema.ts` and `*_create_schema.json`.
2. `pnpm payload migrate:create create_schema`.
3. Give the two new files the old name, and make `index.ts` match, with the content last.

A database made before that change has to be created again, which deletes what was edited in it. The photos go with it:

```
docker compose down --volumes
rm -rf site/media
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
