@echo off
start "Smart Fitness Backend" cmd /k "cd /d %~dp0backend && if not exist .venv python -m venv .venv && call .venv\Scripts\activate && pip install -r requirements.txt && if not exist .env copy .env.example .env && python -m uvicorn app.main:app --reload --port 8000"
start "Smart Fitness Frontend" cmd /k "cd /d %~dp0frontend && npm install && npm run dev"
echo Se abrieron dos terminales: Backend y Frontend.
echo Configura backend\.env con GEMINI_API_KEY para habilitar IA real.
pause
