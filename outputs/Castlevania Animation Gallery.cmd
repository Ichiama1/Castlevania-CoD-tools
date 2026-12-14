@echo off
cd /d "%~dp0"
if not defined COD_PYTHON set "COD_PYTHON=py"
"%COD_PYTHON%" -B -X utf8 "%~dp0Gallery\gallery.py"
if errorlevel 1 pause
