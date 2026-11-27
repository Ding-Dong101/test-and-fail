import os
import re

risk_path = r"C:\Users\NUKE\Desktop\FundedNext Instant\risk_management.py"

with open(risk_path, "r", encoding="utf-8") as f:
    risk_content = f.read()

# Fix the indentation issue
# We need 4 spaces for the 'if', and 8 spaces for the body
bad_code = """        if FIXED_LOT_SIZE > 0:
        print(f"Forcing fixed volume: {FIXED_LOT_SIZE}")
        return FIXED_LOT_SIZE"""

good_code = """    if FIXED_LOT_SIZE > 0:
        print(f"Forcing fixed volume: {FIXED_LOT_SIZE}")
        return FIXED_LOT_SIZE"""

risk_content = risk_content.replace(bad_code, good_code)

with open(risk_path, "w", encoding="utf-8") as f:
    f.write(risk_content)

print("Fixed indentation in risk_management.py")
