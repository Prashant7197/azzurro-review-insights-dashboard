FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Run as an unprivileged user.
RUN useradd --create-home --uid 1000 appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status == 200 else 1)"

# On every start: apply migrations, add labelled demo data only if the database is empty
# (set SEED_DEMO_DATA=false to skip), then serve the API.
CMD ["sh", "-c", "alembic upgrade head && if [ \"${SEED_DEMO_DATA:-true}\" = \"true\" ]; then python -m app.cli seed-synthetic --if-empty; fi && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
