@echo off
title TerrariaBot
cd /d "%~dp0"
if exist TerrariaBot.exe (
  TerrariaBot.exe %*
) else (
  py -3.11 main.py %*
)
pause
