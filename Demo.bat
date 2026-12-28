@echo off
cd /d "%~dp0"
py -3 Code\server.py --demo
if errorlevel 1 pause
