FROM python:3.13-slim

LABEL org.opencontainers.image.title="Banner Simulator sintético"
LABEL org.opencontainers.image.version="1.4.0"

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY banner-simulator/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY banner-simulator/app ./app
COPY config ./config

RUN mkdir -p /data
EXPOSE 8080

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8080}\""]

