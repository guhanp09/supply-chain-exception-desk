FROM node:22-bookworm-slim AS web
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=web /build/node_modules/angular ./node_modules/angular
COPY web ./web
COPY scripts/build_site.py scripts/pilot_report.py ./scripts/
COPY supplyops ./supplyops
COPY data ./data
COPY output/replay.json ./output/replay.json
RUN python -m scripts.build_site
ENV SUPPLYOPS_MODE=replay PORT=8080
USER 65532
CMD ["sh", "-c", "exec uvicorn supplyops.server:from_environment --factory --host 0.0.0.0 --port $PORT"]
