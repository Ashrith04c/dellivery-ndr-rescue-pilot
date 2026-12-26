FROM node:24-alpine AS ui
WORKDIR /src
COPY package*.json ./
RUN npm ci
COPY *.tsx *.css *.mjs index.html tsconfig.json ./
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py report.json ./
COPY data ./data
COPY --from=ui /src/dist ./dist
CMD ["uvicorn","main:app","--host","0.0.0.0"]
