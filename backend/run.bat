@echo off
python -m venv .venv
call .venv\Scripts\activate
pip install -r requirements.txt
if not exist .env copy .env.example .env >nul
python -m uvicorn app.main:app --reload --port 8000
