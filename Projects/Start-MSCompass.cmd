@echo off
powershell.exe -NoLogo -NoProfile -Sta -ExecutionPolicy RemoteSigned -File "%~dp0launch-integrated.ps1"
if errorlevel 1 pause
