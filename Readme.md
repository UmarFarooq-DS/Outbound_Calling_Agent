# Ultra Low-Latency AI Voice Calling Agent

A high-performance AI voice calling system that collects user information (name, email, company) using Twilio, ElevenLabs TTS, and advanced optimization techniques.

## 📁 Project Structure

```
v2/
├── voice_agent.py      # Main calling agent script
├── requirements.txt    # Python dependencies
├── run.sh             # Startup script
├── .env               # Environment variables (API keys)
├── Readme.md          # This file
└── voice/               # Virtual environment (created automatically)
```

## 🏗️ System Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   Phone Call    │────│   Twilio Voice   │────│  Flask Webhook  │
│   (+1xxxxxxxxx) │    │   (+14122755364) │    │   (port 5000)   │
└─────────────────┘    └──────────────────┘    └─────────────────┘
                                                         │
                       ┌─────────────────────────────────┼─────────────────────────────────┐
                       │                                 │                                 │
                       ▼                                 ▼                                 ▼
              ┌─────────────────┐              ┌─────────────────┐              ┌─────────────────┐
              │   ElevenLabs    │              │   Parallel      │              │   MongoDB       │
              │   TTS API       │              │   Processing    │              │  (Docker)       │
              │                 │              │   Threads       │              │                 │
              │ Voice ID:       │              │ • TTS Pool      │              │ Port: 27017     │
              │ 21m00Tcm4Tlv... │              │ • Processing    │              │ Container: mongodb │
              └─────────────────┘              └─────────────────┘              └─────────────────┘
                       ▲
                       │
              ┌─────────────────┐
              │     ngrok       │
              │  Tunnel Server  │
              │                 │
              │ 073bf8882fe0... │
              │    .ngrok.app   │
              └─────────────────┘
```

## ⚡ Performance Features

- **Pre-generated TTS**: Questions converted to audio before calls
- **Parallel Processing**: Multiple thread pools for different operations
- **Instant Transitions**: Zero waiting between questions
- **Smart Extraction**: Regex-based instant data parsing
- **No Retry Policy**: Intelligent fallbacks prevent delays
- **Docker MongoDB**: Containerized database for consistency

## 🚀 Quick Start

### 1. Prerequisites Check
```bash
# Check if you're in the right directory
pwd
# Should show: /home/umar/Desktop/ZyloSolution/assignment/v2

# Verify files exist
ls
# Should show: Readme.md  requirements.txt  run.sh  voice_agent.py

# Check Docker
docker ps
# Should show mongodb container running
```

### 2. Environment Setup
Your `.env` is already configured with:
- ✅ Twilio credentials (Account SID, Auth Token, Phone Number)
- ✅ ElevenLabs API key and Voice ID
- ✅ MongoDB URI (localhost:27017)
- ✅ Ngrok tunnel URL

### 3. Start MongoDB (if not running)
```bash
# If mongodb container is not running, it will be started automatically by run.sh
# Or manually start it:
docker start mongodb

# Or create new container if needed:
docker run -d --name mongodb -p 27017:27017 -v mongodb_data:/data/db mongo:latest
```

### 4. Start Ngrok (in separate terminal)
```bash
# Install ngrok if not installed
sudo snap install ngrok

# Start tunnel
ngrok http 5000

# Copy the HTTPS URL and update .env file NGROK_AUTH_TOKEN
```

### 5. Run the Agent
```bash
# Make script executable
chmod +x run.sh

# Start a call
./run.sh +1234567890
```

## 🔧 Manual Setup (Alternative)

```bash
# Activate virtual environment
source voice/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start MongoDB container
docker start mongodb

# Run directly
python voice_agent.py +1234567890
```

## 📊 Current Configuration

### Twilio Setup
- **Account SID**: `ACXXXXXXXXXXXXXXXXXXXXXXX`
- **Phone Number**: `+14122755364`
- **Webhook**: Handles incoming call responses

### ElevenLabs TTS
- **Voice ID**: `21m00Tcm4TlvDq8ikWAM`
- **Model**: Turbo v2.5 for ultra-low latency
- **Optimization**: Level 4 streaming latency

### Database
- **MongoDB**: Docker container on port 27017
- **Container**: `mongodb` (auto-started by run.sh)
- **Database**: `calling_agent.conversations`

### Ngrok Tunnel
- **URL**: `https://073bf8882fe0.ngrok-free.app`
- **Purpose**: Exposes local Flask server to Twilio webhooks

## 🗄️ Data Collection

The agent collects:
1. **Name**: "What's your first name?"
2. **Email**: "What's your email? Say it like 'john at gmail dot com'"
3. **Company**: "What company do you work for?"

All data is stored in MongoDB with call metadata and timestamps.

## 🔍 Troubleshooting

### Common Issues:
- **"MongoDB not running"**: `docker start mongodb`
- **"ngrok connection failed"**: Check if ngrok is running and URL is correct in `.env`
- **"Twilio webhook timeout"**: Verify ngrok URL is accessible
- **"ElevenLabs API error"**: Check API key validity

### Debug Commands:
```bash
# Check containers
docker ps

# Check virtual environment
which python

# Check dependencies
pip list | grep -E "(flask|twilio|requests)"

# Test MongoDB connection
docker exec -it mongodb mongosh --eval "db.adminCommand('ping')"
```

## 🚦 Usage Examples

```bash
# US number
./run.sh +1234567890

# International number
./run.sh +447123456789

# Local number (will add +1 prefix)
./run.sh 2345678901
```
