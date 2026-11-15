#!/usr/bin/env bash
# Project Nadeem — 1-Click VPS Deployment Script
set -e

echo "=== Installing Project Nadeem on Cloud VPS ==="

# 1. Update system and install Docker & Docker Compose
if ! command -v docker &> /dev/null; then
    echo "Installing Docker..."
    curl -fsSL https://get.docker.com -o get-docker.sh
    sh get-docker.sh
    rm get-docker.sh
fi

# 2. Build and run Nadeem in the background
echo "Building container..."
docker compose build

echo "Starting Nadeem background service..."
docker compose up -d

echo "=== Nadeem is now running 24/7 in the cloud! ==="
echo "To view QR code or live logs, run: docker compose logs -f"
