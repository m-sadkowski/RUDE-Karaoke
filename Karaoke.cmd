@echo off
cd /d "%~dp0"
runtime\Scripts\python.exe karaoke.py
if errorlevel 1 pause
