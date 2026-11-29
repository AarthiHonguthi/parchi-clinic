FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data HF_HOME=/data/hf

COPY requirements.txt requirements-voice.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Optional voice-based speaker detection (pyannote). Off by default so the image stays small.
# Turn on with: WITH_VOICE=1 docker compose up --build
ARG WITH_VOICE=0
RUN if [ "$WITH_VOICE" = "1" ]; then \
      pip install --no-cache-dir torch torchaudio --index-url https://download.pytorch.org/whl/cpu && \
      pip install --no-cache-dir -r requirements-voice.txt ; \
    fi

COPY app ./app
COPY migrations ./migrations
COPY seed ./seed

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
