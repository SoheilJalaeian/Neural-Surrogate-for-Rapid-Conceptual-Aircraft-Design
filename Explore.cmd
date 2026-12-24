@echo off
cd /d "%~dp0"
if not exist ".clean\Scripts\python.exe" (
 echo Run setup.ps1 first. See README.md.
 pause
 exit /b 1
)
".clean\Scripts\python.exe" -m streamlit run app\explorer.py --server.headless=false --server.address=127.0.0.1
