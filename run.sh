#!/bin/bash

# Ultra Low-Latency AI Calling Agent Runner
# Usage: ./run.sh <phone_number>

set -e

# Check if phone number provided
if [ $# -eq 0 ]; then
    echo "❌ Usage: ./run.sh <phone_number>"
    echo "Example: ./run.sh +1234567890"
    exit 1
fi

PHONE_NUMBER=$1

echo "🚀 Ultra Low-Latency AI Calling Agent"
echo "====================================="

# Check if virtual environment exists
if [ ! -d "voice" ]; then
    echo "🔧 Creating virtual environment 'voice'..."
    python3 -m venv voice
fi

# Activate virtual environment
echo "📦 Activating virtual environment (voice)..."
source voice/bin/activate

# Install dependencies from requirements.txt
if [ -f "requirements.txt" ]; then
    echo "⬇️ Installing dependencies from requirements.txt..."
    pip install -r requirements.txt
else
    echo "❌ requirements.txt not found!"
    exit 1
fi

# Check if .env file exists
if [ ! -f ".env" ]; then
    echo "❌ .env file not found! Please create it with your API keys."
    exit 1
fi

# Check if MongoDB container is running
if ! docker ps | grep -q "mongodb"; then
    echo "🐳 MongoDB container not running. Starting MongoDB..."
    
    # Check if container exists but is stopped
    if docker ps -a | grep -q "mongodb"; then
        echo "🔄 Starting existing MongoDB container..."
        docker start mongodb
    else
        echo "🚀 Creating new MongoDB container..."
        docker run -d \
            --name mongodb \
            -p 27017:27017 \
            -v mongodb_data:/data/db \
            mongo:latest
    fi
    
    # Wait for MongoDB to be ready
    echo "⏳ Waiting for MongoDB to be ready..."
    sleep 5
else
    echo "✅ MongoDB container is already running"
fi

# Check if ngrok is running (optional check)
if ! pgrep -f "ngrok" > /dev/null; then
    echo "⚠️ Warning: ngrok doesn't seem to be running."
    echo "📝 Make sure to run: ngrok http 5000"
    echo "📝 And update NGROK_AUTH_TOKEN in .env with the HTTPS URL"
fi

# Run the voice agent
echo "🎤 Starting Voice Agent..."
echo "📞 Calling: $PHONE_NUMBER"
echo "====================================="

python voice_agent.py "$PHONE_NUMBER"