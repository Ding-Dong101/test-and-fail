import sqlite3
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "bot_data.db")

def get_connection():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def init_db():
    conn = get_connection()
    c = conn.cursor()
    
    # Trades table
    c.execute('''
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            action TEXT,
            entry_price REAL,
            sl_price REAL,
            tp_price REAL,
            status TEXT DEFAULT 'OPEN',
            pnl REAL DEFAULT 0.0
        )
    ''')
    
    # Account Stats table
    c.execute('''
        CREATE TABLE IF NOT EXISTS account_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            balance REAL,
            equity REAL,
            free_margin REAL
        )
    ''')
    
    # AI Logs table
    c.execute('''
        CREATE TABLE IF NOT EXISTS ai_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            event_type TEXT,
            details TEXT
        )
    ''')
    
    conn.commit()
    conn.close()

def log_trade(action, entry_price, sl_price, tp_price):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        INSERT INTO trades (action, entry_price, sl_price, tp_price)
        VALUES (?, ?, ?, ?)
    ''', (action, entry_price, sl_price, tp_price))
    conn.commit()
    conn.close()

def update_account_stats(balance, equity, free_margin):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        INSERT INTO account_stats (balance, equity, free_margin)
        VALUES (?, ?, ?)
    ''', (balance, equity, free_margin))
    conn.commit()
    conn.close()

def log_ai_event(event_type, details):
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        INSERT INTO ai_logs (event_type, details)
        VALUES (?, ?)
    ''', (event_type, details))
    conn.commit()
    conn.close()

# Initialize on import
init_db()
