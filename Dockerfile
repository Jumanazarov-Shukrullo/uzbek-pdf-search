FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TOKENIZERS_PARALLELISM=false \
    EMBEDDING_MODEL_DIR=/opt/sahifa-model
WORKDIR /app

COPY scripts/fetch_model.py /tmp/fetch_model.py
RUN python /tmp/fetch_model.py "$EMBEDDING_MODEL_DIR"

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN python manage.py collectstatic --noinput \
    && useradd --system --no-create-home app
USER app
