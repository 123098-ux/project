import pandas as pd
import numpy as np

# ==========================================
# 1. CONFIGURATION
# ==========================================
# We generate 1 month of data (minute-by-minute)
DAYS = 30
INTERVAL_MINS = 1 
TOTAL_STEPS = (24 * 60 * DAYS) // INTERVAL_MINS

# Create the Time Index
timestamps = pd.date_range(start="2024-01-01", periods=TOTAL_STEPS, freq=f"{INTERVAL_MINS}T")
df = pd.DataFrame({'timestamp': timestamps})
df['hour'] = df['timestamp'].dt.hour

# ==========================================
# 2. INPUT SIMULATION (SENSORS)
# ==========================================

# --- A. Solar & Light (Sine Wave Pattern) ---
# Solar mimics the sun: Peaks at noon, zero at night.
def get_solar_pattern(hour):
    if 6 <= hour <= 18:
        return np.sin((hour - 6) * np.pi / 12)
    return 0

df['solar_potential'] = df['hour'].apply(get_solar_pattern)

# Add "Cloud Noise": Random small drops in voltage
cloud_noise = np.random.normal(0, 0.5, len(df))
df['solar_voltage_v'] = (df['solar_potential'] * 24) + cloud_noise

# Add "Heavy Clouds": 5% chance of voltage dropping significantly
cloud_events = np.random.choice([0, 1], size=len(df), p=[0.95, 0.05])
df.loc[cloud_events == 1, 'solar_voltage_v'] *= 0.3 
df['solar_voltage_v'] = df['solar_voltage_v'].clip(lower=0)

# Light Sensor (Lux) follows solar but has ambient variance
df['light_lux'] = (df['solar_voltage_v'] * 50) + np.random.normal(0, 10, len(df))
df['light_lux'] = df['light_lux'].clip(lower=0)

# --- B. Grid Voltage (The "Brownout" Scenario) ---
# 94% Normal (230V), 3% Blackout (0V), 3% Brownout (160V - Dangerous)
grid_scenarios = [230, 0, 160]
grid_probs = [0.94, 0.03, 0.03]
df['grid_voltage_v'] = np.random.choice(grid_scenarios, size=len(df), p=grid_probs)
# Add normal fluctuations (+/- 2V)
df['grid_voltage_v'] += np.random.normal(0, 2, len(df))
df['grid_voltage_v'] = df['grid_voltage_v'].clip(lower=0)

# --- C. Temperature & Sensor Failure ---
# Temperature mimics sun with a delay (Peak at 2 PM)
df['temperature_c'] = 25 + (5 * np.sin((df['hour'] - 10) * np.pi / 12)) + np.random.normal(0, 0.5, len(df))

# CRITICAL SCENARIO: Sensor Broken (-999)
# 0.2% chance the sensor fails completely
sensor_fail_prob = 0.002 
sensor_fails = np.random.choice([0, 1], size=len(df), p=[1-sensor_fail_prob, sensor_fail_prob])
df.loc[sensor_fails == 1, 'temperature_c'] = -999 

# Humidity is roughly inverse to temperature
df['humidity_pct'] = 60 - (df['temperature_c'] - 25)*2 + np.random.normal(0, 5, len(df))
df.loc[sensor_fails == 1, 'humidity_pct'] = 50 # Default if sensor fails

# --- D. Motion with "Latch/Memory" ---
# Motion isn't just a random flicker. If detected, it stays "Active" for 15 mins.
# This teaches the LSTM not to turn off lights instantly.

# Raw probability of motion (High in evening, low at night)
def get_raw_motion_prob(hour):
    if 0 <= hour < 6: return 0.01   # Sleeping
    if 6 <= hour < 9: return 0.6    # Morning Routine
    if 9 <= hour < 17: return 0.1   # Work/School
    if 17 <= hour < 23: return 0.7  # Evening Active
    return 0.05                     # Late Night

raw_motion_prob = df['hour'].apply(get_raw_motion_prob)
raw_trigger = (np.random.rand(len(df)) < raw_motion_prob).astype(int)

# Apply 15-minute Latch
motion_latched = np.zeros(len(df), dtype=int)
countdown = 0
for i in range(len(df)):
    if raw_trigger[i] == 1:
        countdown = 15 # Reset timer to 15 mins
    if countdown > 0:
        motion_latched[i] = 1
        countdown -= 1
df['motion'] = motion_latched

# ==========================================
# 3. OUTPUT GENERATION (RULE-BASED LOGIC)
# ==========================================

# --- A. Safe Mode (The Safety Layer) ---
# Trigger Safe Mode if: Sensor is -999 OR Voltage is unstable (Brownout)
df['safe_mode'] = 0
df.loc[df['temperature_c'] == -999, 'safe_mode'] = 1 
df.loc[(df['grid_voltage_v'] < 180) & (df['grid_voltage_v'] > 10), 'safe_mode'] = 1

# --- B. Power Source Selector ---
# Logic: Use Solar if > 18V. 
# If Grid is bad (<180V), FORCE Solar if available. If both bad, None.
df['power_source'] = 'Grid' 
df.loc[df['solar_voltage_v'] > 18, 'power_source'] = 'Solar'
bad_grid = (df['grid_voltage_v'] < 180)
df.loc[bad_grid & (df['solar_voltage_v'] > 12), 'power_source'] = 'Solar'
df.loc[bad_grid & (df['solar_voltage_v'] <= 12), 'power_source'] = 'None'

# --- C. Bulb Control ---
# ON if: Motion Detected AND Room is Dark (< 50 Lux)
df['bulb_state'] = 0
df.loc[(df['motion'] == 1) & (df['light_lux'] < 50), 'bulb_state'] = 1

# --- D. AC Control ---
# ON if: Motion Detected AND Hot (> 26C) AND Safe Mode is OFF
df['ac_state'] = 0
df['ac_mode'] = 'OFF'
df['ac_temp'] = 24.0

ac_condition = (df['motion'] == 1) & (df['temperature_c'] > 26) & (df['safe_mode'] == 0)
df.loc[ac_condition, 'ac_state'] = 1

# AC Mode: COOL if > 30C, else ECO
df.loc[(ac_condition) & (df['temperature_c'] > 30), 'ac_mode'] = 'COOL'
df.loc[(ac_condition) & (df['temperature_c'] <= 30), 'ac_mode'] = 'ECO'

# AC Temp: Dynamic setting (Hotter outside = Lower AC temp)
df.loc[ac_condition, 'ac_temp'] = 24 - ((df['temperature_c'] - 26) * 0.5)
df['ac_temp'] = df['ac_temp'].clip(18, 26).round(1)

# SAFETY OVERRIDE: If Safe Mode is ON, AC must be OFF
df.loc[df['safe_mode'] == 1, 'ac_state'] = 0
df.loc[df['safe_mode'] == 1, 'ac_mode'] = 'OFF'

# ==========================================
# 4. EXPORT
# ==========================================
final_columns = [
    'timestamp', 
    'light_lux', 'temperature_c', 'humidity_pct', 'solar_voltage_v', 'grid_voltage_v', 'motion', # INPUTS
    'power_source', 'bulb_state', 'ac_state', 'ac_mode', 'ac_temp', 'safe_mode' # OUTPUTS
]

final_df = df[final_columns]
final_df.to_csv('entriq_robust_dataset.csv', index=False)

print(f"Dataset Generated Successfully: {len(final_df)} rows.")
print("Safe Mode Events:", final_df['safe_mode'].sum())
print(final_df.head())