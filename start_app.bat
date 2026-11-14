@echo off
cd /d C:\dev\ai_bi_assistant
call .venv\Scripts\activate
python -m streamlit run app.py
pause
