FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ .
COPY config/ /config/
RUN chmod +x /app/start-production.sh
EXPOSE 8000
CMD ["/app/start-production.sh"]
