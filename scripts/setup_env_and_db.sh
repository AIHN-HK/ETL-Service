#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
VENV_PATH="$ROOT_DIR/venv"
REQUIREMENTS_PATH="$ROOT_DIR/requirements.txt"

echo "Starting setup for knowledge-ingestion-service..."

# 1. Create venv if not exists
if [ ! -d "$VENV_PATH" ]; then
    echo "Creating virtual environment at $VENV_PATH..."
    python3 -m venv "$VENV_PATH"
else
    echo "Virtual environment already exists."
fi

# 2. Activate venv/Define python path
PYTHON_PATH="$VENV_PATH/bin/python"
if [ ! -f "$PYTHON_PATH" ]; then
    # Fallback check for Windows style if running in git bash mixed env (unlikely but safe)
    PYTHON_PATH="$VENV_PATH/Scripts/python"
fi

if [ ! -f "$PYTHON_PATH" ]; then
    echo "Error: Could not find python executable in venv."
    exit 1
fi

# 3. Install dependencies
echo "Installing dependencies..."
"$PYTHON_PATH" -m pip install --upgrade pip
"$PYTHON_PATH" -m pip install -r "$REQUIREMENTS_PATH"

# 4. Start Docker containers
echo "Starting Docker containers..."
cd "$ROOT_DIR"
docker-compose up -d

echo "Waiting for services to be ready (15s)..."
sleep 15

# 5. Run DB setup scripts
echo "Running MongoDB setup..."
"$PYTHON_PATH" "database/mongodb/setup.py"

echo "Running Elasticsearch setup..."
"$PYTHON_PATH" "database/elasticsearch/setup.py"

echo "Setup completed successfully!"
