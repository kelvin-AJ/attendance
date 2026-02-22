import serial
import requests
import time

# --- CONFIGURATION ---
SERIAL_PORT = 'COM14' 
BAUD_RATE = 9600
FLASK_URL = 'http://127.0.0.1:5000/update_data'
MESSAGE_URL = 'http://127.0.0.1:5000/update_message'
CMD_URL = 'http://127.0.0.1:5000/get_command'

def read_from_arduino():
    print(f"--- Ikeja Stake Advanced Attendance Bridge ---")
    print(f"Connecting to Arduino on {SERIAL_PORT}...")
    
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=2)
        time.sleep(2)
        print("Connected! SYSTEM READY.")
    except Exception as e:
        print(f"ERROR: Could not connect to {SERIAL_PORT}. {e}")
        return

    while True:
        try:
            if ser.in_waiting > 0:
                line = ser.readline().decode('utf-8', errors='ignore').strip()
                
                if not line:
                    continue

                # Log everything for visibility
                print(f"Arduino: {line[:50]}..." if len(line) > 50 else f"Arduino: {line}")

                # Check for commands from the UI
                try:
                    cmd_resp = requests.get(CMD_URL, timeout=1)
                    if cmd_resp.status_code == 200:
                        cmd_data = cmd_resp.json()
                        if cmd_data.get('command') == 'WIPE':
                            ser.write(b"WIPE\n")
                            print("!!! MANUALLY TRIGGERED WIPE COMMAND SEND TO ARDUINO !!!")
                except:
                    pass

                # Handle Batch and Enrollment Signals
                if "DATA:" in line:
                    try:
                        data_part = line.split("DATA:")[1]
                        parts = data_part.split(",")
                        action = parts[0]
                        finger_id = parts[1]
                        
                        payload = {'action': action, 'id': int(finger_id)}
                        
                        if action == "MATCH" and len(parts) > 2:
                            payload['score'] = int(parts[2])
                        elif action == "ENROLL" and len(parts) > 2:
                            payload['template'] = parts[2]
                            
                        resp = requests.post(FLASK_URL, json=payload, timeout=2)
                        
                        if resp.status_code == 200:
                            print(f">>> {action}: Recorded ID {finger_id}")
                            
                    except Exception as e:
                        print(f"Parsing Error: {e} | Line: {line}")

                elif "SIGNAL:OVERFLOW" in line:
                    try:
                        requests.post(FLASK_URL, json={'action': 'OVERFLOW'}, timeout=5)
                        print("!!! BATCH FULL: Triggered PC Export and Reset !!!")
                    except:
                        pass

                # Handle Status Messages
                elif any(msg in line for msg in ["Waiting", "detect", "remove", "Ready"]):
                    try:
                        requests.post(MESSAGE_URL, json={'message': line}, timeout=2)
                    except:
                        pass

        except serial.SerialException:
            print("Lost connection. Reconnecting...")
            time.sleep(2)
            break
        except Exception as e:
            print(f"Bridge Error: {e}")

if __name__ == "__main__":
    while True:
        read_from_arduino()
        time.sleep(2)
