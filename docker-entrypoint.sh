#!/bin/sh
set -e

# Start unified FastAPI backend (Study View + Quiz Engine + Progress Dashboard)
uvicorn app.backend:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

cleanup() {
    kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup INT TERM

# Wait briefly for FastAPI to begin listening before Streamlit opens
i=0
while [ "$i" -lt 20 ]; do
    if python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/app/health', timeout=1)" >/dev/null 2>&1; then
        break
    fi
    i=$((i + 1))
    sleep 0.5
done

# Start unified Streamlit frontend
exec streamlit run app/main.py \
    --server.port 8501 \
    --server.address 0.0.0.0 \
    --server.headless true
