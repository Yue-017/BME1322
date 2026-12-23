@echo off
powershell.exe -NoLogo -NoProfile -Sta -ExecutionPolicy RemoteSigned -File "%~dp0launch-integrated.ps1" -Port 8502
if errorlevel 1 pause
