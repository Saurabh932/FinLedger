FROM python:3.14-slim

# Preventing python from writing bytecode files.
ENV PYTHONDONTWRITEBYTECODE=1

# Ensure application logs appear immediately
ENV PYTHONNUNBUFFERED=1

WORKDIR /app

# Install python dependencies first
COPY requirements-dev.txt .

RUN pip install --no-cache-dir -r requirements-dev.txt

# Copy application source and migration files.
COPY app/ ./app/
COPY alembic/ ./alembic/
COPY alembic.ini .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]