FROM python:3.11-slim
WORKDIR /app
COPY src /app/src
COPY tests /app/tests
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["python3", "-m", "pickcard", "--ledger", "/workshop/pickcard.log", "serve", "--host", "0.0.0.0"]
