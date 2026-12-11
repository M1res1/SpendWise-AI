FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/hf-cache

WORKDIR /app

# PyTorch for the fine-tuned categorizer. The CUDA build uses the NVIDIA GPU when Docker
# gives the container one (docker-compose.gpu.yml) and also runs on the CPU without it.
# CPU-only machines can build a much smaller image: TORCH_INDEX=https://download.pytorch.org/whl/cpu
ARG TORCH_INDEX=https://download.pytorch.org/whl/cu124
RUN pip install --no-cache-dir torch --index-url ${TORCH_INDEX}

# build context is the repo root (see docker-compose.yml)
COPY backend/requirements.txt backend/requirements-ml.txt /app/
RUN pip install --no-cache-dir -r /app/requirements-ml.txt

# demo data generator: the first start creates and loads the 50 demo users
COPY data/generate.py /app/demo_data/generate.py
COPY backend/ /app/
COPY models/ /app/models/

EXPOSE 8000

# migrations -> demo data if the database is empty -> API
CMD ["sh", "-c", "alembic upgrade head && python -m app.bootstrap && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
