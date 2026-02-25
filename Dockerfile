# Build and run on any system with Docker: docker build -t btc5min . && docker run --env-file python/.env -it btc5min
FROM python:3.11-slim

WORKDIR /app/python

COPY python/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY python/ .

# Optional: pass .env at run time with --env-file python/.env
CMD ["python", "main_btc_5min.py"]
