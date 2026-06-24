# xai_engine.py - Raspberry Pi 4 Optimized (Vectorized Inference)
import numpy as np

def calculate_xai_scores(model, base_sequence, base_pred_ac, base_pred_source):
    """
    LAYER 1: Feature Importance (Occlusion Sensitivity)
    OPTIMIZATION: Batched inference for 6x speedup on Pi 4
    """
    feature_names = ['Light', 'Temperature', 'Humidity', 'Solar Voltage', 'Grid Voltage', 'Motion']
    
    # Create a batch of 6 perturbed sequences
    batch_seq = np.repeat(base_sequence, len(feature_names), axis=0)
    
    for i in range(len(feature_names)):
        batch_seq[i, :, i] = 0.0 # Occlude feature i
        
    # ONE single prediction call instead of 6 loops
    batch_preds = model.predict(batch_seq, verbose=0)
    
    scores = {}
    for i, name in enumerate(feature_names):
        diff_source = np.sum(np.abs(base_pred_source - batch_preds[0][i]))
        diff_ac = np.abs(base_pred_ac - batch_preds[2][i][0])
        total_impact = diff_source + (diff_ac * 2.0)
        scores[name] = float(total_impact)

    total_score = sum(scores.values()) + 1e-9
    for k in scores:
        scores[k] = round((scores[k] / total_score) * 100, 1)
        
    return scores

def analyze_trend(sequence, feature_idx):
    """
    Helper: Calculates Slope of last 15 steps
    """
    history = sequence[0, -15:, feature_idx] 
    x = np.arange(len(history))
    slope, _ = np.polyfit(x, history, 1)
    
    if slope > 0.02: return "rising rapidly 📈"
    elif slope > 0.005: return "increasing"
    elif slope < -0.02: return "dropping fast 📉"
    elif slope < -0.005: return "falling"
    else: return "stable"

def analyze_context(sensor_data):
    """ Helper: Semantic Context """
    ctx = {}
    t = sensor_data.temperature_c
    if t > 35: ctx['temp'] = "scorching heat"
    elif t > 30: ctx['temp'] = "high heat"
    elif t > 25: ctx['temp'] = "warmth"
    else: ctx['temp'] = "cool air"

    s = sensor_data.solar_voltage_v
    if s > 22: ctx['solar'] = "peak generation"
    elif s > 18: ctx['solar'] = "viable power"
    else: ctx['solar'] = "low potential"
    
    g = sensor_data.grid_voltage_v
    if g < 180: ctx['grid'] = "unstable"
    else: ctx['grid'] = "stable"
    return ctx

def find_counterfactual_tipping_point(model, base_sequence, current_source, current_ac, current_temp):
    """
    LAYER 2: Counterfactual Search (Vectorized for Pi 4)
    """
    msg = ""
    
    # CASE A: Grid -> Solar (Search 12V to 28V)
    if current_source == "Grid":
        # Create 32 test scenarios at once (0.5V steps)
        v_values = np.arange(12.0, 28.0, 0.5)
        batch_seq = np.repeat(base_sequence, len(v_values), axis=0)
        
        # Modify the batch
        for i, v in enumerate(v_values):
            batch_seq[i, :, 3] = v / 25.0 
            
        # Heavy Calculation: Run ONCE
        preds = model.predict(batch_seq, verbose=0)
        
        # Analyze results in pure Python (Fast)
        for i, v in enumerate(v_values):
            if preds[0][i][2] > 0.6: # If Solar prob > 60%
                gap = v - base_sequence[0, -1, 3] * 25.0
                gap = max(0.1, gap)
                msg = f" 💡 INSIGHT: Solar output is insufficient. Needs +{gap:.1f}V boost to switch."
                return msg # Return early to save time
    
    # CASE B: AC OFF -> AC ON (Search Temp)
    if current_ac == "OFF":
        t_values = np.arange(current_temp, 42.0, 0.5)
        if len(t_values) > 0:
            batch_seq = np.repeat(base_sequence, len(t_values), axis=0)
            
            for i, t in enumerate(t_values):
                batch_seq[i, :, 1] = t / 50.0
                
            preds = model.predict(batch_seq, verbose=0)
            
            for i, t in enumerate(t_values):
                if preds[2][i][0] > 0.5: 
                    gap = t - current_temp
                    msg = f" 💡 INSIGHT: System projects AC activation if temp rises by +{gap:.1f}°C."
                    return msg

    return msg

def generate_smart_explanation(xai_scores, sensor_data, decision, model, base_sequence):
    """
    LAYER 3: Narrative Generation
    """
    top_feature = max(xai_scores, key=xai_scores.get)
    ctx = analyze_context(sensor_data)
    
    # Trends (Fast numpy calc)
    temp_trend = analyze_trend(base_sequence, 1)
    solar_trend = analyze_trend(base_sequence, 3)
    
    # Counterfactuals (Now Vectorized)
    tipping_msg = find_counterfactual_tipping_point(
        model, base_sequence, decision['power_source'], decision['ac_state'], sensor_data.temperature_c
    )

    narrative = ""

    if decision['safety_triggered']:
        if sensor_data.grid_voltage_v < 180:
            return f"⚠️ SAFETY ALERT: Grid is {ctx['grid']} ({sensor_data.grid_voltage_v:.1f}V). Emergency shutdown active."
        return "⚠️ MALFUNCTION: Sensor error detected. Safe Mode engaged."

    if decision['power_source'] == "Solar":
        narrative = f"✅ SUSTAINABLE: Running on Solar ({sensor_data.solar_voltage_v:.1f}V). Voltage is {solar_trend}, ensuring {ctx['solar']}."

    elif decision['ac_state'] == "ON":
        narrative = f"❄️ COOLING: AC active due to {ctx['temp']} ({sensor_data.temperature_c:.1f}°C). "
        narrative += f"The AI detects temperature is {temp_trend}, prioritizing {top_feature} ({xai_scores[top_feature]}%)."

    else:
        if sensor_data.motion == 0:
            narrative = "🌱 SAVING MODE: Room vacant. Systems idle to conserve energy."
        else:
            narrative = f"⚖️ MONITORING: AC is OFF. Temp is {temp_trend} but remains within comfort limits."

    if tipping_msg:
        narrative += tipping_msg

    return narrative