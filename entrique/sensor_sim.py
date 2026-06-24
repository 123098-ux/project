# sensor_sim.py - SMART SIMULATION WITH AUTOMATED VERIFICATION
import requests
import time
import random

API_URL = "http://localhost:8000/update_sensors"
PHASE_DURATION = 15 # Seconds per scenario

# ANSI Colors for Terminal Output
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
RESET = "\033[0m"

def get_demo_scenario():
    """
    Returns a tuple: (sensor_data_dict, expected_results_dict)
    The 'expected_results' dict defines what the AI *SHOULD* do.
    """
    cycle_time = time.time() % (PHASE_DURATION * 6)
    
    # ---------------------------------------------------------
    # SCENARIO 1: IDEAL SUNNY DAY (Solar Power Demo)
    # ---------------------------------------------------------
    if cycle_time < PHASE_DURATION:
        print(f"\n{YELLOW}☀️  SCENARIO 1: SUNNY DAY (High Solar > 22V){RESET}")
        data = {
            "light_lux": random.uniform(800, 1000), "temperature_c": 31.0, 
            "humidity_pct": 40.0, "solar_voltage_v": 24.5, "grid_voltage_v": 230.0, "motion": 1
        }
        # We expect the AI to switch to Solar
        expectations = {"power_source": "Solar"} 
        return data, expectations
    
    # ---------------------------------------------------------
    # SCENARIO 2: CLOUDY AFTERNOON (Edge Case Demo)
    # ---------------------------------------------------------
    elif cycle_time < (PHASE_DURATION * 2):
        print(f"\n{YELLOW}☁️  SCENARIO 2: CLOUDY (Medium Solar ~18V){RESET}")
        data = {
            "light_lux": 500.0, "temperature_c": 29.0, 
            "humidity_pct": 55.0, "solar_voltage_v": 18.0, "grid_voltage_v": 230.0, "motion": 1
        }
        # 18V is often too low/borderline, usually defaults to Grid
        expectations = {"power_source": "Grid"} 
        return data, expectations

    # ---------------------------------------------------------
    # SCENARIO 3: EMPTY ROOM (Energy Saver Demo)
    # ---------------------------------------------------------
    elif cycle_time < (PHASE_DURATION * 3):
        print(f"\n{YELLOW}🏃  SCENARIO 3: EMPTY ROOM (No Motion){RESET}")
        data = {
            "light_lux": 300.0, "temperature_c": 30.0, 
            "humidity_pct": 50.0, "solar_voltage_v": 5.0, "grid_voltage_v": 230.0, "motion": 0
        }
        # No motion means everything should be OFF
        expectations = {"ac_state": "OFF", "bulb_state": "OFF"}
        return data, expectations

    # ---------------------------------------------------------
    # SCENARIO 4: EXTREME HEATWAVE (Comfort Mode Demo)
    # ---------------------------------------------------------
    elif cycle_time < (PHASE_DURATION * 4):
        print(f"\n{YELLOW}🔥  SCENARIO 4: EXTREME HEAT (36°C){RESET}")
        data = {
            "light_lux": 800.0, "temperature_c": 36.5, 
            "humidity_pct": 30.0, "solar_voltage_v": 12.0, "grid_voltage_v": 230.0, "motion": 1
        }
        # Heatwave = AC ON and Mode COOL
        expectations = {"ac_state": "ON", "ac_mode": "COOL"}
        return data, expectations

    # ---------------------------------------------------------
    # SCENARIO 5: EVENING RELAX (Lighting Demo)
    # ---------------------------------------------------------
    elif cycle_time < (PHASE_DURATION * 5):
        print(f"\n{YELLOW}🌙  SCENARIO 5: EVENING (Dark < 50 Lux){RESET}")
        data = {
            "light_lux": 20.0, "temperature_c": 24.0, 
            "humidity_pct": 60.0, "solar_voltage_v": 0.0, "grid_voltage_v": 230.0, "motion": 1
        }
        # Dark + Motion = Lights ON
        expectations = {"bulb_state": "ON"}
        return data, expectations

    # ---------------------------------------------------------
    # SCENARIO 6: BROWNOUT (Safety Demo)
    # ---------------------------------------------------------
    else:
        print(f"\n{YELLOW}⚠️  SCENARIO 6: BROWNOUT (Dangerous Voltage){RESET}")
        data = {
            "light_lux": 300.0, "temperature_c": 28.0, 
            "humidity_pct": 55.0, "solar_voltage_v": 5.0, "grid_voltage_v": 155.0, "motion": 1
        }
        # Safety Trigger must handle this -> AC OFF
        expectations = {"ac_state": "OFF", "safety_triggered": True}
        return data, expectations

def verify_response(actual, expected):
    """
    Compares AI response with expectations and prints a report.
    """
    passed = True
    report = []

    for key, val in expected.items():
        ai_val = actual.get(key)
        
        # Comparison Logic
        if ai_val == val:
            report.append(f"   ✅ {key}: {ai_val} (Correct)")
        else:
            passed = False
            report.append(f"   ❌ {key}: Expected {val}, Got {ai_val}")

    # Print Final Verdict
    for line in report:
        print(line)
    
    if passed:
        print(f"{GREEN}   >> TEST PASSED: Logic Verified{RESET}")
    else:
        print(f"{RED}   >> TEST FAILED: AI Deviation Detected{RESET}")

# --- MAIN LOOP ---
print("📡 STARTING SMART VALIDATION LOOP...")
print(f"Cycling 6 Scenarios every {PHASE_DURATION} seconds.")

while True:
    # 1. Get Data AND Expectations
    sim_data, expected_results = get_demo_scenario()
    
    try:
        # 2. Send to AI
        response = requests.post(API_URL, json=sim_data)
        
        if response.status_code == 200:
            res_json = response.json()
            
            # 3. Run Verification
            verify_response(res_json, expected_results)
            
            # Print Extra Context (Narrative)
            msg = res_json.get('xai_text', '')
            print(f"   🗣️  Narrative: {msg[:60]}...")
            
        else:
            print(f"{RED}❌ Server Error: {response.status_code}{RESET}")

    except Exception as e:
        print(f"{RED}❌ Connection Failed. Is main.py running?{RESET}")

    print("-" * 50)
    time.sleep(2)