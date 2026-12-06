#!/bin/sh
set -e
python manage.py migrate --noinput
# In-memory matchmaking and game rooms require a single worker.
exec uvicorn config.asgi:application --host 0.0.0.0 --port 8000 --workers 1
