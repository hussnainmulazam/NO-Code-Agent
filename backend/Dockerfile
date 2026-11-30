FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:0.8.8 /uv /usr/local/bin/uv

COPY pyproject.toml alembic.ini ./
COPY alembic ./alembic
COPY app ./app

RUN uv venv /app/.venv && \
    uv pip install --python /app/.venv/bin/python --no-cache .

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
