@echo off
powershell.exe -NoLogo -NoProfile -Sta -ExecutionPolicy RemoteSigned -File "%~dp0launch-integrated.ps1" -Configure
if errorlevel 1 pause
