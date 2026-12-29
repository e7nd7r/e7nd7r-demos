FROM ghcr.io/astral-sh/uv:0.13.6-python3.14-alpine
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY agents agents
COPY src src
RUN uv sync --locked --no-dev
CMD ["uv", "run", "--no-sync", "uvicorn", "chat.main:app", "--host", "0.0.0.0"]
