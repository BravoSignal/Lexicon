@echo off
cd /d "%~dp0"
if not exist .venv py -3 -m venv .venv || goto :fail
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt || goto :fail
if not exist ..\backend\lt python ..\backend\install_languagetool.py || goto :fail
python -m lexicon_overlay.app
:fail
pause
