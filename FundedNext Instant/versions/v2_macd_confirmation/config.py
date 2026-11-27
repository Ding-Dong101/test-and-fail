# Bot Configuration

SYMBOL = "XAUUSD"
BOT_NAME = "Utopibot"

# ICT Strategy Profiles
STRATEGIES = [
    {"name": "SCALP", "trend": "M15", "setup": "M5", "entry": "M1"},
    {"name": "SWING", "trend": "H4", "setup": "H1", "entry": "M15"}
]

MAGIC_NUMBER = 777123 # Unique identifier for trades placed by this bot

# Risk Management
STOP_TRADING_BALANCE = 5.0
RISK_PER_TRADE_PERCENT = 0.02 # Base risk if balance is high, but hard limit is $1890
MAX_DAILY_LOSS_PERCENT = 0.05 # Stop trading if down 5% in a single day
MAX_POSITIONS = 3             # Maximum concurrent positions allowed
FIXED_LOT_SIZE = 0.01  # Fixed aggressive lot size

# Signal Mode
SEND_SIGNALS_ONLY = False     # If False, bot will actually place trades/orders on MT5

# Target Take Profit
USE_DYNAMIC_TP = True # Set to True to use dynamic TP (based on Risk/Reward), False for fixed $5 TP
FIXED_TP_USD = 5.0
DYNAMIC_RR_RATIO = 2.0 # Risk/Reward ratio for dynamic TP (e.g., 2.0 means TP is 2x the Stop Loss distance)

# Telegram Notifications
TELEGRAM_BOT_TOKEN = "8916621667:AAHykffayhF-7Wh0iyHAi1KVz0l7WQ-99tk"
TELEGRAM_CHAT_ID = "-1003962233033"
