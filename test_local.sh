#!/bin/bash

# Local Testing Script for PROgress Tracker

echo "======================================"
echo "PROgress Tracker - Local Test Setup"
echo "======================================"

# Check Python installation
if ! command -v python3 &> /dev/null; then
    echo "Error: Python 3 is not installed"
    exit 1
fi

# Create virtual environment
echo "Creating virtual environment..."
python3 -m venv venv

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install -r requirements.txt

# Set test environment variables
export FLASK_ENV=development
export SECRET_KEY=test-secret-key-12345678901234567890
export MAIL_USERNAME=test@progresstracker.ca
export MAIL_PASSWORD=test-password

echo ""
echo "======================================"
echo "Starting PROgress Tracker locally..."
echo "======================================"
echo ""
echo "Access the application at: http://localhost:8080"
echo "Press Ctrl+C to stop the server"
echo ""

# Run the application
python app.py