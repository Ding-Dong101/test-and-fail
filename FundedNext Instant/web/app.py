from flask import Flask, render_template, jsonify
import sqlite3

app = Flask(__name__)
import os
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "bot_data.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/stats')
def api_stats():
    conn = get_db()
    c = conn.cursor()
    
    # Get latest account stats
    c.execute("SELECT * FROM account_stats ORDER BY timestamp DESC LIMIT 10")
    stats = [dict(row) for row in c.fetchall()]
    
    # Get latest trades
    c.execute("SELECT * FROM trades ORDER BY timestamp DESC LIMIT 10")
    trades = [dict(row) for row in c.fetchall()]
    
    # Get latest AI logs
    c.execute("SELECT * FROM ai_logs ORDER BY timestamp DESC LIMIT 10")
    ai_logs = [dict(row) for row in c.fetchall()]
    
    conn.close()
    
    return jsonify({
        'stats': stats,
        'trades': trades,
        'ai_logs': ai_logs
    })

if __name__ == '__main__':
    app.run(debug=True, port=5000, use_reloader=False)
