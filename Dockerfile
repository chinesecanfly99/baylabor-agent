FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PORT=8000

WORKDIR /app

# Local optical recognition and a speech fallback. No remote file conversion.
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-chi-sim tesseract-ocr-chi-tra tesseract-ocr-eng espeak-ng libgomp1 \
    && rm -rf /var/lib/apt/lists/*
ENV OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 BAYLABOR_SPEECH_MODEL=/opt/coach-asr

# Install dependencies first for optimal layer caching
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt

# Mandarin speech stays inside the app, independent of model API keys.
COPY tools/install_coach_asr.py /tmp/
RUN pip install --no-cache-dir numpy==1.26.4 sherpa-onnx==1.12.40 && \
    python /tmp/install_coach_asr.py && python -c "import sherpa_onnx, numpy"

# Copy source code and statutory data registries (no secrets!)
COPY src ./src
COPY data ./data
COPY eval_v2 ./eval_v2

# Run as non-root user for HKCSPA production container hardening
RUN useradd --create-home --shell /bin/bash appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["sh", "-c", "uvicorn baylabor.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
