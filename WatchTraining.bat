@echo off
cd /d "%~dp0"
if not defined BAYLABOR_OPS_DB set "BAYLABOR_OPS_DB=%~dp0.baylabor\agent.sqlite3"
py -3 -E -s training\watch.py
if errorlevel 1 pause
