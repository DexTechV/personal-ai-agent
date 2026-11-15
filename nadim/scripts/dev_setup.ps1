# scripts/dev_setup.ps1 — Project Nadim Environment Setup Script for Windows 11

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "       Project Nadim — Windows 11 Developer Setup         " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Check Python version
$pythonVersion = python --version 2>&1
Write-Host "[1/4] Checking Python: $pythonVersion" -ForegroundColor Green

# 2. Install Python Dependencies
Write-Host "[2/4] Installing required Python packages..." -ForegroundColor Yellow
pip install pydantic httpx websockets cryptography rich pyyaml PyQt6

# 3. Check / Pull Ollama Model
Write-Host "[3/4] Checking Ollama local LLM..." -ForegroundColor Yellow
if (Get-Command ollama -ErrorAction SilentlyContinue) {
    Write-Host "Ollama detected. Ensuring qwen3:8b is pulled..." -ForegroundColor Green
    ollama pull qwen3:8b
} else {
    Write-Host "Note: Ollama not found in PATH. Install from https://ollama.com for local GPU inference." -ForegroundColor DarkYellow
}

# 4. Verify Tailscale Network
Write-Host "[4/4] Checking Tailscale VPN..." -ForegroundColor Yellow
if (Get-Command tailscale -ErrorAction SilentlyContinue) {
    Write-Host "Tailscale detected." -ForegroundColor Green
    tailscale status
} else {
    Write-Host "Note: Tailscale recommended for encrypted laptop-phone mesh without public ports." -ForegroundColor DarkYellow
}

Write-Host "`nSetup complete! You can run the live story simulation with:" -ForegroundColor Cyan
Write-Host "   python nadim\demo_story.py`n" -ForegroundColor White
