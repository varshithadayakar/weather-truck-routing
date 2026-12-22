FROM node:20-slim AS web
WORKDIR /web
COPY frontend/ .
RUN npm install && npm run build

FROM python:3.12-slim
WORKDIR /app/backend
COPY backend/ .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=web /web/dist ../frontend/dist
CMD gunicorn config.wsgi -b 0.0.0.0:${PORT:-8000} --timeout 120
