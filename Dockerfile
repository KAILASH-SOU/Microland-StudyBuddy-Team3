FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STUDYBUDDY_BACKEND_URL=http://127.0.0.1:8000

WORKDIR /app

# Install Python dependencies first for better layer caching
COPY app/requirements.txt /app/app/requirements.txt
RUN pip install --no-cache-dir -r /app/app/requirements.txt

# Copy full StudyBuddy project
COPY . /app

RUN chmod +x /app/docker-entrypoint.sh

EXPOSE 8501 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/app/health', timeout=2)" || exit 1

ENTRYPOINT ["/app/docker-entrypoint.sh"]
