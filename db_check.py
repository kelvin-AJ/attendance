import sqlite3
import difflib

def check_db():
    conn = sqlite3.connect('attendance.db')
    cursor = conn.cursor()
    cursor.execute("SELECT finger_id, name, template FROM users")
    users = cursor.fetchall()
    
    if not users:
        print("Database is empty.")
        return

    print(f"Found {len(users)} users.")
    
    for i in range(len(users)):
        for j in range(i + 1, len(users)):
            id1, name1, t1 = users[i]
            id2, name2, t2 = users[j]
            
            if t1 and t2:
                matcher = difflib.SequenceMatcher(None, t1, t2)
                score = matcher.ratio()
                print(f"Similarity between {name1} and {name2}: {score:.4f}")

if __name__ == "__main__":
    check_db()
