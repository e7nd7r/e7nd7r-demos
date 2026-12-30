# e7nd7r-demos
Demos of conversational websites and AI agents, one folder per project

## Run the site

With Docker installed:

```
docker compose up --build
```

Then open http://localhost:3000. It comes with the content of an invented hotel. Edit it in the admin panel, at http://localhost:3000/admin, with the example user in `site/.env.example`.

The chat's server is at http://localhost:8000. To get answers from it, put a key of Claude's API in `chat/.env`:

```
ANTHROPIC_API_KEY=...
```
