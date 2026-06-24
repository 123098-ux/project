import serial
import time

# ⚠️ UPDATE THIS TO MATCH YOUR DEVICE MANAGER
PORT = '/dev/ttyUSB0'   # <--- Change this to COM4, COM5, etc.
BAUD = 115200   # <--- Make sure your Arduino code has Serial.begin(115200)

print(f"🕵️ Looking for data on {PORT} at {BAUD} baud...")

try:
    ser = serial.Serial(PORT, BAUD, timeout=1)
    time.sleep(2) # Give connection time to settle
    print("✅ Port Opened! Listening...")

    while True:
        if ser.in_waiting > 0:
            # Read raw bytes and try to decode
            raw = ser.readline()
            try:
                decoded = raw.decode('utf-8').strip()
                print(f"📩 RECEIVED: {decoded}")
            except:
                print(f"⚠️ RAW (Error decoding): {raw}")
        else:
            # print(".", end="", flush=True) # Uncomment to see heartbeat
            time.sleep(0.1)

except serial.SerialException:
    print(f"❌ ERROR: Could not open {PORT}.")
    print("   1. Check if Arduino IDE Serial Monitor is open (CLOSE IT).")
    print("   2. Check if the Port Name is correct.")
    print("   3. Unplug and replug the USB cable.")