# server.py
from flask import Flask, request, jsonify
import sqlite3
from datetime import datetime

app = Flask(__name__)

# ----------- ROUTE /insert -----------

@app.route("/insert", methods=["POST"])
def insert_data():
    try:
        data = request.get_json()  # <-- Arduino sends JSON
        sensor_id = data.get("sensor_id")
        temperature = data.get("temperature")
        humidity = data.get("humidity")

        # --- SQLite insert ---

        conn = sqlite3.connect("capteurs.db")
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mesures (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                DateHeure TEXT,
                Capteur_ID INTEGER,
                Température REAL,
                Humidité REAL
            )
        """)

        cursor.execute("""
            INSERT INTO mesures (DateHeure, Capteur_ID, Température, Humidité)
            VALUES (?, ?, ?, ?)
        """, (datetime.now(), sensor_id, temperature, humidity))

        conn.commit()
        conn.close()

        return jsonify({"status": "OK", "received": data})

    except Exception as e:
        return jsonify({"error": str(e)}), 400



# ------------- RUN SERVER -------------

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)