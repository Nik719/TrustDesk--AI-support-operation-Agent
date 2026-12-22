@echo off
rem Starts TrustDesk: database, backend and frontend. Extra arguments go to run.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
