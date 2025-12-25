#!/bin/bash
# Smule Parser Incremental Run Script
# This script runs the parser in incremental mode and sends email reports

# Change to the script directory
cd "$(dirname "$0")"

# Activate virtual environment if it exists
if [ -d "venv" ]; then
    source venv/bin/activate
fi

# Run the parser with incremental mode and email
python3 smule_selenium_parser.py --check-initiators --incremental --send-email

# Deactivate virtual environment if it was activated
if [ -d "venv" ]; then
    deactivate
fi
