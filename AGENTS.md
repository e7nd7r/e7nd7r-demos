# Commands

The site is in `site/`. Run the `pnpm` commands there, and the `docker compose` ones from any folder of the repository.

## What a fresh clone needs first

Docker, and Node 24.22.3 or a later 24. Then, in `site/`:

```
corepack enable pnpm
cp .env.example .env
pnpm install
pnpm exec playwright install chromium
```

## Check

Everything that CI runs: format, lint, build, types, migrations and tests. Port 3000 must be free.

```
docker compose up -d --wait db
pnpm check
```

Only some of the tests, after `pnpm migrate`:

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

The site is at http://localhost:3000 and its admin panel at http://localhost:3000/admin.

While changing the code:

```
docker compose up -d --wait db
pnpm migrate
pnpm dev
```

As it is now, all in containers:

```
docker compose up -d --wait --build
docker compose down
```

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

It has its own database and photos, at http://localhost:3001:

```
SITE_PORT=3001 DB_PORT=5433 docker compose -p site-copy up -d --wait --build
```

To delete it with its data:

```
docker compose -p site-copy down --volumes --rmi local
```
