@echo off
echo 🚀 Starting ENTRIQ-Lite System (Conda Env: entrique)...

:: 1. Start Main Server (Backend)
:: We use 'call conda activate' to switch environments inside the new window
start "ENTRIQ Backend" cmd /k "call conda activate entrique && python main.py"

:: 2. Wait 3 seconds for server to boot
timeout /t 3 /nobreak >nul

:: 3. Start Serial Bridge (Hardware)
start "Hardware Bridge" cmd /k "call conda activate entrique && python serial_bridge.py"

echo ✅ System is live! Check the two new windows.