@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
python -m pytest -v
pause
