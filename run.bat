@echo off
REM Double-click this file to start the Dual-Agent Interview Simulator.
REM It just delegates to run.ps1 (which finds a Python that has the dependencies).
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1"
if errorlevel 1 pause
endlocal
