import sqlite3
import random
import time
from datetime import datetime
import math


# Connexion à la base SQLite

conn = sqlite3.connect("capteurs.db")
cursor = conn.cursor()


# Création de la table si elle n'existe pas (avec tes colonnes actuelles)

cursor.execute("""
CREATE TABLE IF NOT EXISTS mesures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    DateHeure DATETIME NOT NULL,
    Capteur_ID INTEGER NOT NULL,
    Température REAL NOT NULL,
    Humidité REAL NOT NULL
)
""")

# Fonction pour générer une mesure réaliste

def generer_mesure(capteur_id):
    now = datetime.now()
    heure = now.hour + now.minute/60.0

    # Variation sinus pour simuler la journée (24h)

    # Température : min ~18°C la nuit, max ~28°C vers 15h

    temperature_base = 23 + 5 * math.sin((heure/24.0) * 2 * math.pi - math.pi/2)
    temperature = round(temperature_base + random.uniform(-0.5, 0.5), 2)

    # Humidité : inverse de la température (plus humide la nuit)

    humidite_base = 55 - 10 * math.sin((heure/24.0) * 2 * math.pi - math.pi/2)
    humidite = round(humidite_base + random.uniform(-2, 2), 2)
    timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
    return (capteur_id, temperature, humidite, timestamp)

print("Simulation réaliste en cours... (Ctrl+C pour arrêter)")


# Boucle infinie : génère toutes les 5 secondes

try:
    while True:
        for capteur_id in range(3, 11):  # 8 capteurs simulés
            capteur_id, temperature, humidite, timestamp = generer_mesure(capteur_id)
            cursor.execute(
                "INSERT INTO mesures (Capteur_ID, Température, Humidité, DateHeure) VALUES (?, ?, ?, ?)",
                (capteur_id, temperature, humidite, timestamp)
            )
        conn.commit()
        print(f"{datetime.now()} : mesures insérées pour 8 capteurs")
        time.sleep(5)  # attendre 5 secondes
except KeyboardInterrupt:
    print("Arrêt de la simulation.")
finally:
    conn.close()