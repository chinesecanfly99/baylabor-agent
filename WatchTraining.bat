@echo off
cd /d "%~dp0"
py -3 -E -s training\watch.py
if errorlevel 1 pause
