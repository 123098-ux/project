# main.py - ENTRIQ-Lite Backend System
import numpy as np
import pickle
import uvicorn
import os
import time
from collections import Counter # For voting
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from tensorflow.keras.models import load_model

# IMPORT THE SMART XAI ENGINE
from xai_engine import calculate_xai_scores, generate_smart_explanation

# --- 1. SETUP & LOADING ARTIFACTS ---
print("⏳ Loading ENTRIQ Brain...")
model = load_model('entriq_lstm_model.h5', compile=False)

with open('entriq_scalers.pkl', 'rb') as f:
    artifacts = pickle.load(f)
    scaler = artifacts['input_scaler']
    ps_encoder = artifacts['ps_encoder']
    ac_mode_encoder = artifacts['ac_mode_encoder']
    temp_scaler = artifacts['temp_scaler']

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 2. DATA MODELS ---
class SensorData(BaseModel):
    light_lux: float
    temperature_c: float
    humidity_pct: float
    solar_voltage_v: float
    grid_voltage_v: float
    motion: int

class OverrideCommand(BaseModel):
    target: str 
    state: str  

# --- 3. GLOBAL SYSTEM STATE & BUFFER ---
latest_system_state = {
    "sensor_data": {},
    "ai_decision": {},
    "overrides": {"ac": "AUTO", "bulb": "AUTO"},
    "last_updated": 0,
    "total_savings_inr": 0.0
}

# 🧠 MEMORY BUFFER (Stores last 5 decisions)
BUFFER_SIZE = 5
decision_buffer = {
    "source": [],
    "ac": [],
    "bulb": []
}

def get_majority_vote(history_list):
    """Returns the most common element in the list (Voting)"""
    if not history_list: return None
    return Counter(history_list).most_common(1)[0][0]

# --- 4. API ROUTES ---
@app.get("/")
async def read_root():
    if os.path.exists("dashboard.html"):
        return FileResponse("dashboard.html")
    return {"error": "dashboard.html not found"}

@app.post("/set_override")
def set_override(cmd: OverrideCommand):
    global latest_system_state
    latest_system_state["overrides"][cmd.target] = cmd.state
    return {"status": "success", "overrides": latest_system_state["overrides"]}

# --- 6. API ROUTE: SENSOR UPDATE (THE MAIN BRAIN) ---
@app.post("/update_sensors")
def receive_data(data: SensorData):
    global latest_system_state, decision_buffer
    
    # A. PREPROCESS INPUT
    input_list = [
        data.light_lux, data.temperature_c, data.humidity_pct,
        data.solar_voltage_v, data.grid_voltage_v, data.motion
    ]
    scaled_input = scaler.transform([input_list]) 
    sequence = np.repeat(scaled_input[np.newaxis, :, :], 30, axis=1)

    # B. AI PREDICTION
    preds = model.predict(sequence, verbose=0)
    
    base_ac_prob = preds[2][0][0]
    base_source_probs = preds[0]

    # C. RUN XAI ENGINE
    xai_scores = calculate_xai_scores(model, sequence, base_ac_prob, base_source_probs)

    # D. DECODE RAW AI OUTPUTS
    raw_source = ps_encoder.inverse_transform([np.argmax(preds[0])])[0]
    raw_bulb = int(preds[1][0][0] > 0.5)
    raw_ac = int(preds[2][0][0] > 0.5)
    res_mode = ac_mode_encoder.inverse_transform([np.argmax(preds[3])])[0]
    res_temp = float(temp_scaler.inverse_transform(preds[4])[0][0])

    # ---------------------------------------------------------
    # E. LOGIC OVERRIDES (APPLIED TO RAW SIGNAL FIRST)
    # ---------------------------------------------------------
    
    # 💡 Rule: Smart Lighting (Dark + Motion = ON)
    if data.light_lux < 50 and data.motion == 1:
        raw_bulb = 1
        
    # 💰 Rule: Money Saver (Solar > 12V = Solar)
    if data.solar_voltage_v >= 12.0:
        raw_source = "Solar"

    # 🆕 Rule: Blackout Protection (Grid < 10V = Solar)
    if data.grid_voltage_v < 10:
        raw_source = "Solar"

    # ---------------------------------------------------------
    # 🗳️ F. VOTING ENGINE (STABILIZATION LAYER)
    # ---------------------------------------------------------
    
    # 1. Add current raw decisions to buffer
    decision_buffer["source"].append(raw_source)
    decision_buffer["ac"].append(raw_ac)
    decision_buffer["bulb"].append(raw_bulb)
    
    # 2. Keep buffer size fixed at 5
    if len(decision_buffer["source"]) > BUFFER_SIZE:
        decision_buffer["source"].pop(0)
        decision_buffer["ac"].pop(0)
        decision_buffer["bulb"].pop(0)
        
    # 3. Calculate Majority Vote (The Smoothed Result)
    # Convert 1/0 back to Strings for final output
    voted_source = get_majority_vote(decision_buffer["source"])
    voted_ac_int = get_majority_vote(decision_buffer["ac"])
    voted_bulb_int = get_majority_vote(decision_buffer["bulb"])
    
    final_ac = "ON" if voted_ac_int == 1 else "OFF"
    final_bulb = "ON" if voted_bulb_int == 1 else "OFF"

    # ---------------------------------------------------------
    # G. SAFETY LAYER (EMERGENCY OVERRIDES) 🛡️
    # ---------------------------------------------------------
    # Note: Safety rules act INSTANTLY. They bypass the voting buffer.
    
    safety_trigger = False

    # Rule 1: Brownout (Unstable Grid)
    if data.grid_voltage_v < 180 and data.grid_voltage_v >= 10:
        final_ac = "OFF"
        res_mode = "OFF"
        safety_trigger = True
    
    # Rule 2: Sensor Failure
    if data.temperature_c == -999:
        final_ac = "OFF"
        safety_trigger = True

    # ---------------------------------------------------------
    # H. MANUAL OVERRIDE LAYER 🕹️
    # ---------------------------------------------------------
    if latest_system_state["overrides"]["ac"] != "AUTO":
        if not (safety_trigger and latest_system_state["overrides"]["ac"] == "ON"):
            final_ac = latest_system_state["overrides"]["ac"]
            
    if latest_system_state["overrides"]["bulb"] != "AUTO":
        final_bulb = latest_system_state["overrides"]["bulb"]

    # I. CALCULATE SAVINGS 💰
    if voted_source == "Solar":
        latest_system_state["total_savings_inr"] += 0.50

    # J. GENERATE SMART NARRATIVE 🗣️
    current_decision_context = {
        "power_source": voted_source,
        "ac_state": final_ac,
        "safety_triggered": safety_trigger
    }
    
    smart_text = generate_smart_explanation(
        xai_scores, 
        data, 
        current_decision_context, 
        model,
        sequence
    )

    # K. UPDATE STATE
    decision_packet = {
        "power_source": voted_source,
        "bulb_state": final_bulb,
        "ac_state": final_ac,
        "ac_mode": res_mode,
        "ac_temp": res_temp,
        "safety_triggered": safety_trigger,
        "savings": round(latest_system_state["total_savings_inr"], 2),
        "xai_explanation": xai_scores,
        "xai_text": smart_text
    }

    latest_system_state["sensor_data"] = data.dict()
    latest_system_state["ai_decision"] = decision_packet
    latest_system_state["last_updated"] = time.time()

    return decision_packet

# --- 7. API ROUTE: STATUS FOR DASHBOARD ---
@app.get("/get_status")
def get_dashboard_data():
    return latest_system_state

# --- 8. START SERVER ---
if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)