@echo off
chcp 65001 >nul
python -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m unittest test_engine.py
if errorlevel 1 pause & exit /b 1
python run_pipeline.py
pause
