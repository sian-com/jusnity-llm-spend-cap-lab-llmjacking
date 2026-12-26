FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd -r appuser && useradd -r -g appuser -s /sbin/nologin appuser

RUN mkdir /state && chown appuser:appuser /state
WORKDIR /app
COPY server.py store.py budget.py audit.py config.json ./

USER appuser
EXPOSE 8000
CMD ["python", "server.py"]
