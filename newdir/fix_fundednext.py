import os
import re

main_path = r"C:\Users\NUKE\Desktop\FundedNext Instant\main.py"
notifier_path = r"C:\Users\NUKE\Desktop\FundedNext Instant\notifier.py"

# 1. Update main.py to enforce MAX_POSITIONS check
with open(main_path, "r", encoding="utf-8") as f:
    main_content = f.read()

# Add the import if missing
if "from execution import has_open_positions_or_orders" not in main_content:
    main_content = main_content.replace(
        "from execution import place_limit_order", 
        "from execution import place_limit_order, has_open_positions_or_orders"
    )

# Add the position limit check before evaluating strategies
check_logic = """            # Prevent overtrading: Check MAX_POSITIONS
            if has_open_positions_or_orders(SYMBOL):
                # Don't place new trades if we already have 3 open
                time.sleep(10)
                continue
                
            # 3. Strategy Evaluation (Multi-Timeframe ICT)"""

main_content = re.sub(r'# 3\. Strategy Evaluation \(Multi-Timeframe ICT\)', check_logic, main_content)

with open(main_path, "w", encoding="utf-8") as f:
    f.write(main_content)
print("Updated main.py")

# 2. Update notifier.py to catch TimeoutError
with open(notifier_path, "r", encoding="utf-8") as f:
    notifier_content = f.read()

# Make sure we import socket for socket.timeout
if "import socket" not in notifier_content:
    notifier_content = "import socket\n" + notifier_content

# Replace the broad Exception with a more robust try-except
old_try_except = """    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            pass
    except Exception as e:"""

new_try_except = """    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            pass
    except (urllib.error.HTTPError, urllib.error.URLError, socket.timeout, TimeoutError) as e:
        print(f"Telegram API Warning: {e}")
    except Exception as e:"""

notifier_content = notifier_content.replace(old_try_except, new_try_except)

with open(notifier_path, "w", encoding="utf-8") as f:
    f.write(notifier_content)
print("Updated notifier.py")
