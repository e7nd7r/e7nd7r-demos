FROM ghcr.io/astral-sh/uv:0.13.6-python3.14-alpine
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src src
RUN uv sync --locked --no-dev
# An open chat window keeps its connection, and without a limit the server would wait for it to stop.
CMD ["uv", "run", "--no-sync", "uvicorn", "chat.main:app", "--host", "0.0.0.0", "--timeout-graceful-shutdown", "1"]
