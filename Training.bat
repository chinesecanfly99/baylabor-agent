@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -I -c "import runpy,sys;sys.path.insert(0,'training');runpy.run_path('training/studio.py',run_name='__main__')"
) else (
  py -3 -E -s training\studio.py
)
if errorlevel 1 pause
