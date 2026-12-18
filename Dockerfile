FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml config.json ./
COPY radar/ ./radar/

RUN useradd --create-home --shell /bin/bash radar \
    && mkdir -p /app/data /app/output \
    && chown -R radar:radar /app

USER radar

VOLUME ["/app/data", "/app/output"]

ENTRYPOINT ["python", "-m", "radar"]
CMD ["--since-hours", "48"]
