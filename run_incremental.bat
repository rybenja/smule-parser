@echo off
REM Smule Parser Incremental Run Script for Windows
REM This script runs the parser in incremental mode and sends email reports

REM Change to the script directory
cd /d "%~dp0"

REM Activate virtual environment if it exists
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

REM Run the parser with incremental mode and email
python smule_selenium_parser.py --check-initiators --incremental --send-email

REM Deactivate virtual environment if it was activated
if exist "venv\Scripts\activate.bat" (
    call deactivate
)
