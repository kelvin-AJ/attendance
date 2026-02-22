import sqlite3
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
import datetime
import os

app = Flask(__name__)
CORS(app)

DB_PATH = 'attendance.db'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # Table for users/fingerprints
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            finger_id INTEGER,
            batch_id INTEGER,
            name TEXT,
            template TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (finger_id, batch_id)
        )
    ''')
    # Table for attendance logs
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            finger_id INTEGER,
            scanner_ip TEXT,
            match_score REAL,
            detected_template TEXT,
            batch_id INTEGER,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (finger_id, batch_id) REFERENCES users (finger_id, batch_id)
        )
    ''')
    
    # Migration
    try: cursor.execute("ALTER TABLE users ADD COLUMN batch_id INTEGER DEFAULT 1")
    except: pass
    try: cursor.execute("ALTER TABLE attendance ADD COLUMN batch_id INTEGER DEFAULT 1")
    except: pass
    try: cursor.execute("ALTER TABLE attendance ADD COLUMN scanner_ip TEXT")
    except: pass
    try: cursor.execute("ALTER TABLE attendance ADD COLUMN match_score REAL")
    except: pass
    try: cursor.execute("ALTER TABLE attendance ADD COLUMN detected_template TEXT")
    except: pass
        
    conn.commit()
    conn.close()

# Initialize database on startup
init_db()

current_status = "Waiting for Arduino..."
pending_command = None

@app.route('/trigger_wipe', methods=['POST'])
def trigger_wipe():
    global pending_command, current_batch
    pending_command = "WIPE"
    current_batch = 1
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users")
    cursor.execute("DELETE FROM attendance")
    conn.commit()
    conn.close()
    
    print("!!! MANUAL SYSTEM RESET: Database cleared, Batch reset to 1 !!!")
    return jsonify({"status": "wipe_triggered"}), 200

@app.route('/get_command', methods=['GET'])
def get_command():
    global pending_command
    cmd = pending_command
    pending_command = None # Clear after sending
    if cmd:
        return jsonify({"command": cmd}), 200
    return jsonify({"command": None}), 204
@app.route('/')
def index():
    return render_template('index.html')

import csv

current_batch = 1

@app.route('/update_data', methods=['POST'])
def update_data():
    global current_batch
    data = request.get_json()
    action = data.get('action') # ENROLL, MATCH, or OVERFLOW
    finger_id = data.get('id')
    score = data.get('score', 0)
    template = data.get('template', None)
    scanner_ip = request.remote_addr
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    if action == "OVERFLOW":
        # Export current batch to CSV before clearing
        filename = f"attendance_batch_{current_batch}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        cursor.execute("SELECT u.name, a.timestamp FROM attendance a JOIN users u ON a.finger_id = u.finger_id AND a.batch_id = u.batch_id WHERE a.batch_id = ?", (current_batch,))
        rows = cursor.fetchall()
        
        with open(filename, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['Name', 'Timestamp'])
            writer.writerows(rows)
            
        current_batch += 1
        print(f"!!! SENSOR FULL. Exported {len(rows)} records to {filename}. Starting Batch {current_batch}")
        conn.close()
        return jsonify({"status": "batch_cleared", "new_batch": current_batch})

    # Record Attendance
    if action == "ENROLL":
        name = f"Batch {current_batch} - Member {finger_id}"
        cursor.execute("INSERT OR IGNORE INTO users (finger_id, batch_id, name, template) VALUES (?, ?, ?, ?)", 
                       (finger_id, current_batch, name, template))
    
    cursor.execute("SELECT name FROM users WHERE finger_id = ? AND batch_id = ?", (finger_id, current_batch))
    user = cursor.fetchone()
    name = user[0] if user else "Unknown"

    # Normalize score (AS608 confidence is usually 0-255)
    normalized_score = float(score) / 200.0 if score else 0
    if normalized_score > 1.0: normalized_score = 1.0

    cursor.execute("INSERT INTO attendance (finger_id, batch_id, scanner_ip, match_score, detected_template) VALUES (?, ?, ?, ?, ?)", 
                   (finger_id, current_batch, scanner_ip, normalized_score, template))
    
    conn.commit()
    conn.close()
    
    print(f">>> {action}: {name} logged (Score: {normalized_score:.2f})")
    return jsonify({"status": "success", "name": name, "batch": current_batch}), 200

@app.route('/update_message', methods=['POST'])
def update_message():
    global current_status
    data = request.get_json()
    if data:
        current_status = data.get('message')
    return jsonify({"status": "success"}), 200

@app.route('/get_status', methods=['GET'])
def get_status():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Get last 10 logs with names, IPs, match scores, and templates
    cursor.execute('''
        SELECT a.timestamp, u.name, u.finger_id, a.scanner_ip, a.match_score, a.detected_template
        FROM attendance a
        JOIN users u ON a.finger_id = u.finger_id
        ORDER BY a.timestamp DESC LIMIT 10
    ''')
    records = [dict(row) for row in cursor.fetchall()]
    
    # Calculate counts
    cursor.execute("SELECT COUNT(*) FROM users WHERE batch_id = ?", (current_batch,))
    current_members = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM users")
    grand_total = cursor.fetchone()[0]

    # Get batch history (summary of previous batches)
    cursor.execute("SELECT batch_id, COUNT(*) as count FROM users WHERE batch_id < ? GROUP BY batch_id ORDER BY batch_id DESC", (current_batch,))
    history = [dict(row) for row in cursor.fetchall()]
    
    # Get total attendance records count
    cursor.execute("SELECT COUNT(*) FROM attendance")
    total = cursor.fetchone()[0]

    conn.close()
    
    return jsonify({
        "status": current_status,
        "records": records,
        "total_attendance": total,
        "current_members": current_members,
        "grand_total_members": grand_total,
        "batch": current_batch,
        "batch_history": history
    })

if __name__ == '__main__':
    # Listen on 0.0.0.0 to allow other devices on the network to connect
    app.run(debug=True, port=5000, host='0.0.0.0')
