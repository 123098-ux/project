# test.py - The Brain of Your IoT System
import numpy as np
import pickle
import pandas as pd
from tensorflow.keras.models import load_model

# 1. Load the Trained Brain
print("⏳ Loading Model & Scalers...")

# FIX IS HERE: Added compile=False to avoid "mse" metric error
model = load_model('entriq_lstm_model.h5', compile=False)

with open('entriq_scalers.pkl', 'rb') as f:
    artifacts = pickle.load(f)
    scaler = artifacts['input_scaler']
    ps_encoder = artifacts['ps_encoder']
    ac_mode_encoder = artifacts['ac_mode_encoder']
    temp_scaler = artifacts['temp_scaler']

print("✅ Model Loaded Successfully!")

# 2. Simulate a single sensor reading (Demo Input)
# In real life, this comes from your sensors
sample_input = {
    'light_lux': 300.0,
    'temperature_c': 28.5,
    'humidity_pct': 60.0,
    'solar_voltage_v': 18.2,
    'grid_voltage_v': 230.0,
    'motion': 1
}

print("\n🧪 Testing with sample input:", sample_input)

# 3. Preprocess Input
input_list = [
    sample_input['light_lux'], 
    sample_input['temperature_c'], 
    sample_input['humidity_pct'],
    sample_input['solar_voltage_v'], 
    sample_input['grid_voltage_v'], 
    sample_input['motion']
]

# Scale inputs
scaled_input = scaler.transform([input_list]) # Shape (1, 6)

# Repeat to make a sequence of 30 (Shape: 1, 30, 6)
# This simulates "30 minutes of identical data" just for this test
sequence = np.repeat(scaled_input[np.newaxis, :, :], 30, axis=1)

# 4. Ask AI for Decision
preds = model.predict(sequence, verbose=0)

# 5. Decode Output
res_source = ps_encoder.inverse_transform([np.argmax(preds[0])])[0]
res_bulb = int(preds[1][0][0] > 0.5)
res_ac = int(preds[2][0][0] > 0.5)
res_mode = ac_mode_encoder.inverse_transform([np.argmax(preds[3])])[0]
res_temp = float(temp_scaler.inverse_transform(preds[4])[0][0])

# 6. Safety Override (Hard Rule Logic)
if sample_input['grid_voltage_v'] < 180 and sample_input['grid_voltage_v'] > 10:
    res_ac = 0
    res_mode = "OFF"
    print("⚠️ Safety Triggered: Brownout Detected!")

print("\n" + "="*30)
print("🤖 ENTRIQ AI DECISION")
print("="*30)
print(f"⚡ Power Source : {res_source}")
print(f"💡 Bulb State   : {'ON' if res_bulb else 'OFF'}")
print(f"❄️ AC State     : {'ON' if res_ac else 'OFF'}")
print(f"⚙️ AC Mode      : {res_mode}")
print(f"🌡️ AC Temp      : {res_temp:.1f}°C")
print("="*30)