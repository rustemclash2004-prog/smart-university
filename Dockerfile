# ---------- Стадия 1: сборка зависимостей ----------
FROM python:3.12-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt .
RUN python -m venv /opt/venv && /opt/venv/bin/pip install -r requirements.txt

# ---------- Стадия 2: минимальный рабочий образ ----------
FROM python:3.12-slim
LABEL org.opencontainers.image.title="smart-university-reservations" \
      org.opencontainers.image.description="Система бронирования лабораторного оборудования" \
      org.opencontainers.image.version="2.0.0"
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
# Секреты (.env) в образ НЕ копируются: они передаются через переменные окружения
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

# Запуск от непривилегированного пользователя
RUN useradd --create-home --uid 10001 appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"

# Сначала миграции БД, затем сервер
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
