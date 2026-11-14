@echo off
cd /d C:\dev\ai_bi_assistant
call .venv\Scripts\activate
python -m pytest -v
pause
