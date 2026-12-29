# Built from the root of the repository, because the site imports `chat-window/`.
FROM node:24.24.0-alpine
WORKDIR /app/site
RUN corepack enable pnpm
COPY pnpm-lock.yaml pnpm-workspace.yaml /app/
COPY site/package.json ./
COPY chat-window/package.json /app/chat-window/
RUN pnpm install --frozen-lockfile
COPY chat-window /app/chat-window
COPY site ./
RUN pnpm build
CMD ["sh", "-c", "pnpm migrate && pnpm start"]
