import serial
import requests
import json
import time
import os

# --- CONFIGURATION ---
# Ensure this matches your Pi's port
SERIAL_PORT = '/dev/ttyUSB0'  
BAUD_RATE = 115200
API_URL = "http://localhost:8000/update_sensors"

def connect_serial():
    """
    Attempts to connect to the Serial Port with retries.
    This prevents crashing on boot when USB isn't ready.
    """
    while True:
        if os.path.exists(SERIAL_PORT):
            try:
                ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
                print(f"✅ Hardware Connected on {SERIAL_PORT}")
                return ser
            except serial.SerialException as e:
                print(f"⚠️ Port exists but busy/error: {e}")
        else:
            print(f"⏳ Waiting for USB Sensor to wake up... ({SERIAL_PORT})")
        
        # Wait 5 seconds before trying again
        time.sleep(5)

# --- MAIN LOOP ---
print("🔌 Starting Bridge System...")

# 1. Initial Connection (Reboot-Proof)
ser = connect_serial()

while True:
    try:
        # 2. Read Data
        if ser.in_waiting > 0:
            try:
                line = ser.readline().decode('utf-8', errors='ignore').strip()
                
                # Only process valid JSON packets
                if line.startswith('{') and line.endswith('}'):
                    # Fix 'nan' issues from sensors
                    clean_line = line.replace('nan', 'null')
                    
                    try:
                        sensor_data = json.loads(clean_line)
                        
                        # Data Sanitization (Fill missing values)
                        if sensor_data.get('temperature_c') is None: 
                            sensor_data['temperature_c'] = 28.0
                        if sensor_data.get('humidity_pct') is None: 
                            sensor_data['humidity_pct'] = 50.0
                        if sensor_data.get('light_lux') is None: 
                            sensor_data['light_lux'] = 500.0

                        # Send to AI Brain
                        try:
                            response = requests.post(API_URL, json=sensor_data)
                            
                            if response.status_code == 200:
                                full_decision = response.json()
                                
                                # Prepare Command for Arduino
                                hardware_command = {
                                    "power_source": full_decision['power_source'],
                                    "ac_state":     full_decision['ac_state'],
                                    "bulb_state":   full_decision['bulb_state'],
                                    "ac_mode":      full_decision['ac_mode'],
                                    "ac_temp":      full_decision['ac_temp']
                                }
                                
                                # Send Back to Hardware
                                msg = json.dumps(hardware_command)
                                ser.write(f"{msg}\n".encode('utf-8'))
                                print(f"🔄 Loop: Sensors -> AI -> {msg}")
                                
                        except requests.exceptions.ConnectionError:
                            print("❌ Backend Offline (Waiting for main.py...)")
                            time.sleep(2)

                    except json.JSONDecodeError:
                        pass # Ignore partial lines

            except Exception as e:
                print(f"⚠️ Data Error: {e}")
        else:
            # Small sleep to prevent 100% CPU usage
            time.sleep(0.05)

    except (serial.SerialException, OSError):
        print("❌ Sensor Disconnected! Attempting to Reconnect...")
        ser.close()
        ser = connect_serial() # Go back to waiting mode