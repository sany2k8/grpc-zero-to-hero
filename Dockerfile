FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Dependency layer: cached until pyproject/lock change.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev

COPY . .
RUN uv sync --frozen --no-dev

EXPOSE 50051
# SERVER_ID defaults to the container hostname (see server/main.py), which
# is what makes each replica identifiable in the load-balancing demo.
CMD ["uv", "run", "python", "-m", "server.main"]
