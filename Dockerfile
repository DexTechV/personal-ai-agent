# Project Nadeem — Cloud VPS Dockerfile
FROM node:22-bullseye-slim AS node_builder

# Install Python 3, build tools
RUN apt-get update && apt-get install -y \
    python3 \
    python3-pip \
    python3-venv \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy and build WhatsApp Baileys Bridge
COPY nadim/core/channels/whatsapp_baileys_bridge/package*.json ./nadim/core/channels/whatsapp_baileys_bridge/
WORKDIR /app/nadim/core/channels/whatsapp_baileys_bridge
RUN npm install
COPY nadim/core/channels/whatsapp_baileys_bridge/ ./
RUN npm run build

# Setup Python environment
WORKDIR /app
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt || true

# Copy source code
COPY . .

# Run Master Live System
CMD ["python3", "run_live.py", "1"]
