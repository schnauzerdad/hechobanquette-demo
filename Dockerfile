FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssl && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir tzdata && useradd -r app
WORKDIR /app
COPY . .
RUN mkdir -p data && chown app data
USER app
ENV HOST=0.0.0.0 PORT=4310 PYTHONUNBUFFERED=1
VOLUME /app/data
EXPOSE 4310
CMD ["python", "server.py"]
