import serial
import json
import csv
import time
import os
from datetime import datetime

# ==========================================
# 1. CONFIGURATION
# ==========================================
SERIAL_PORT = 'COM7'   # <--- CHECK YOUR COM PORT
BAUD_RATE = 115200
CSV_FILENAME = 'entriq_real_dataset.csv'

# Define the columns (Inputs + Calculated Outputs)
CSV_COLUMNS = [
    'timestamp', 
    'light_lux', 'temperature_c', 'humidity_pct', 'solar_voltage_v', 'grid_voltage_v', 'motion', # INPUTS
    'power_source', 'bulb_state', 'ac_state', 'ac_mode', 'ac_temp', 'safe_mode' # OUTPUTS
]

# Initialize CSV if it doesn't exist
if not os.path.exists(CSV_FILENAME):
    with open(CSV_FILENAME, mode='w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
    print(f"🆕 Created new dataset file: {CSV_FILENAME}")
else:
    print(f"📂 Appending to existing file: {CSV_FILENAME}")

# ==========================================
# 2. LOGIC ENGINE (Formerly Feature Engineering)
# ==========================================
def process_logic(inputs):
    """
    Applies the EXACT rules from dataset_aug.py to real sensor data.
    Returns a dictionary with the calculated outputs.
    """
    # Unpack inputs
    lux = inputs.get('light_lux', 0)
    temp = inputs.get('temperature_c', 25)
    solar = inputs.get('solar_voltage_v', 0)
    grid = inputs.get('grid_voltage_v', 230)
    motion = inputs.get('motion', 0)

    # --- A. Safe Mode (The Safety Layer) ---
    safe_mode = 0
    if temp == -999 or temp is None:
        safe_mode = 1
    elif (grid < 180) and (grid > 10): # Brownout condition
        safe_mode = 1

    # --- B. Power Source Selector ---
    # Logic: Use Solar if > 18V. If Grid bad (<180V), force Solar > 12V.
    power_source = 'Grid'
    if solar > 18:
        power_source = 'Solar'
    
    # Brownout Override
    if grid < 180:
        if solar > 12:
            power_source = 'Solar'
        else:
            power_source = 'None'

    # --- C. Bulb Control ---
    # ON if: Motion Detected AND Room is Dark (< 50 Lux)
    bulb_state = 0
    if motion == 1 and lux < 50:
        bulb_state = 1

    # --- D. AC Control ---
    # ON if: Motion Detected AND Hot (> 26C) AND Safe Mode is OFF
    ac_state = 0
    ac_mode = 'OFF'
    ac_temp = 24.0

    if (motion == 1) and (temp > 26) and (safe_mode == 0):
        ac_state = 1
        
        # AC Mode: COOL if > 30C, else ECO
        if temp > 30:
            ac_mode = 'COOL'
        else:
            ac_mode = 'ECO'
            
        # AC Temp: Dynamic setting
        # Formula: 24 - ((temp - 26) * 0.5)
        calc_temp = 24 - ((temp - 26) * 0.5)
        # Clip between 18 and 26
        ac_temp = max(18.0, min(26.0, round(calc_temp, 1)))

    # SAFETY OVERRIDE: If Safe Mode is ON, AC must be OFF
    if safe_mode == 1:
        ac_state = 0
        ac_mode = 'OFF'

    return {
        'power_source': power_source,
        'bulb_state': bulb_state,
        'ac_state': ac_state,
        'ac_mode': ac_mode,
        'ac_temp': ac_temp,
        'safe_mode': safe_mode
    }

# ==========================================
# 3. MAIN LOOP (Data Collection)
# ==========================================
print(f"🔌 Connecting to sensors on {SERIAL_PORT}...")

try:
    ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
    time.sleep(2) # Stabilize connection
    print("✅ Listening for data... (Press Ctrl+C to stop)")

    while True:
        if ser.in_waiting > 0:
            try:
                line = ser.readline().decode('utf-8', errors='ignore').strip()
                
                if line.startswith('{') and line.endswith('}'):
                    # 1. Clean Data (Handle 'nan')
                    clean_line = line.replace('nan', 'null')
                    inputs = json.loads(clean_line)
                    
                    # Fill defaults if null
                    if inputs.get('temperature_c') is None: inputs['temperature_c'] = 25.0
                    if inputs.get('light_lux') is None: inputs['light_lux'] = 500.0

                    # 2. Apply Logic
                    outputs = process_logic(inputs)

                    # 3. Prepare Row
                    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    row = [
                        timestamp,
                        inputs.get('light_lux'),
                        inputs.get('temperature_c'),
                        inputs.get('humidity_pct'),
                        inputs.get('solar_voltage_v'),
                        inputs.get('grid_voltage_v'),
                        inputs.get('motion'),
                        outputs['power_source'],
                        outputs['bulb_state'],
                        outputs['ac_state'],
                        outputs['ac_mode'],
                        outputs['ac_temp'],
                        outputs['safe_mode']
                    ]

                    # 4. Save to CSV
                    with open(CSV_FILENAME, mode='a', newline='') as f:
                        writer = csv.writer(f)
                        writer.writerow(row)

                    print(f"💾 Saved: T={inputs.get('temperature_c')} | Solar={inputs.get('solar_voltage_v')} -> Source={outputs['power_source']}")

            except json.JSONDecodeError:
                pass # Ignore bad lines
            except Exception as e:
                print(f"⚠️ Error: {e}")

except serial.SerialException:
    print(f"❌ Could not open {SERIAL_PORT}. Close Arduino Monitor!")
except KeyboardInterrupt:
    print("\n🛑 Data Collection Stopped.")