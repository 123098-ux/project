#!/bin/bash

# 1. FORCE the script to go to your project folder first
#    This prevents "File not found" errors.
cd /home/talksy/entrique

# 2. Activate Virtual Environment
source venv/bin/activate

# 3. Start Backend Server in Background (&)
echo "🚀 Starting ENTRIQ Backend..."
python3 main.py > backend_log.txt 2>&1 &
BACKEND_PID=$!

# 4. Wait for Server to Boot (8 seconds)
echo "⏳ Waiting for AI Brain to initialize..."
sleep 8

# 5. Start Hardware Bridge
echo "🔌 Starting Serial Bridge..."
# Make sure your port in serial_bridge.py is correct (/dev/ttyUSB0)
python3 serial_bridge.py

# 6. Cleanup: When you press Ctrl+C, kill the background server
kill $BACKEND_PID