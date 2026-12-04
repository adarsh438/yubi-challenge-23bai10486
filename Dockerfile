FROM python:3.12.8-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends make \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.lock pyproject.toml ./
RUN pip install --no-cache-dir -r requirements.lock

COPY Makefile README.md SUBMISSION.md AI_LOG.md ./
COPY data/ ./data/
COPY src/ ./src/
COPY tests/ ./tests/

EXPOSE 8000

CMD ["make", "run"]

