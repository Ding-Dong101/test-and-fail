import os
import re

config_path = r"C:\Users\NUKE\Desktop\FundedNext Instant\config.py"
risk_path = r"C:\Users\NUKE\Desktop\FundedNext Instant\risk_management.py"

# Edit config.py
with open(config_path, "r", encoding="utf-8") as f:
    config_content = f.read()

config_content = re.sub(r'USE_MIN_POSITION_SIZE\s*=\s*True.*', 'FIXED_LOT_SIZE = 0.01  # Fixed aggressive lot size', config_content)
config_content = re.sub(r'FIXED_TP_USD\s*=\s*5\.2', 'FIXED_TP_USD = 5.0', config_content)

with open(config_path, "w", encoding="utf-8") as f:
    f.write(config_content)
    
print("Updated config.py")

# Edit risk_management.py
with open(risk_path, "r", encoding="utf-8") as f:
    risk_content = f.read()

risk_content = risk_content.replace('USE_MIN_POSITION_SIZE', 'FIXED_LOT_SIZE')

old_logic = """    if FIXED_LOT_SIZE:
        print(f"USE_MIN_POSITION_SIZE is True. Forcing minimum volume: {symbol_info.volume_min}")
        return symbol_info.volume_min"""

new_logic = """    if FIXED_LOT_SIZE > 0:
        print(f"Forcing fixed volume: {FIXED_LOT_SIZE}")
        return FIXED_LOT_SIZE"""

# If the old logic is present, replace it. 
# We'll use a regex to be safe since the formatting might be slightly different.
pattern = re.compile(r'if FIXED_LOT_SIZE:.*?return symbol_info\.volume_min', re.DOTALL)
risk_content = pattern.sub(new_logic, risk_content)

with open(risk_path, "w", encoding="utf-8") as f:
    f.write(risk_content)

print("Updated risk_management.py")
