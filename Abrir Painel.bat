@echo off
cd /d "%~dp0"
py -c "import PySide6" 2>nul || py -m pip install -r requirements.txt
start "" pyw app.py
