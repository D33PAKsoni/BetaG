FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    BETAG_AGENTIC_VERIFY=true \
    BETAG_ALLOW_PAID_VERTEX=false

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY static ./static

# Run as non-root user (secure default + compatible with Hugging Face Spaces Docker uid 1000)
RUN useradd -m -u 1000 betag && chown -R betag:betag /app
USER betag

EXPOSE 8080

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
