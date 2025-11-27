# auth_app.py
import streamlit as st
import sqlite3
import os
import hashlib
import binascii
import random
import smtplib
from email.mime.text import MIMEText
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime
from streamlit_autorefresh import st_autorefresh
import io
from datetime import datetime, timedelta

# -----------------------
# Streamlit page config
# -----------------------
st.set_page_config(page_title="ThermoMoiT", layout="wide")
st.sidebar.image("app_logo.jpg", use_container_width=True)

# -----------------------
# Initialize session state
# -----------------------
for key in ["logged_in", "username", "email"]:
    if key not in st.session_state:
        st.session_state[key] = "" if key == "username" else False

# -----------------------
# Database setup
# -----------------------
DB_PATH = "users.db"


def ensure_user_columns():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            salt TEXT NOT NULL,
            pw_hash TEXT NOT NULL
        )
    """)
    cur.execute("PRAGMA table_info(users)")
    columns = [col[1] for col in cur.fetchall()]
    if "email" not in columns:
        cur.execute("ALTER TABLE users ADD COLUMN email TEXT")
    if "temp_max_limit" not in columns:
        cur.execute("ALTER TABLE users ADD COLUMN temp_max_limit REAL")
    if "humidity_max_limit" not in columns:
        cur.execute("ALTER TABLE users ADD COLUMN humidity_max_limit REAL")
    if "temp_min_limit" not in columns:
        cur.execute("ALTER TABLE users ADD COLUMN temp_min_limit REAL")
    if "humidity_min_limit" not in columns:
        cur.execute("ALTER TABLE users ADD COLUMN humidity_min_limit REAL")

    # -----------------------
    # 🆕 Table des alertes
    # -----------------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username   TEXT NOT NULL,
            capteur_id INTEGER,
            alert_type TEXT,
            value      REAL,
            min_limit  REAL,
            max_limit  REAL,
            measure_time TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()


ensure_user_columns()


def get_db():
    return sqlite3.connect(DB_PATH)


# -----------------------
# Helper functions
# -----------------------
def hash_password(password: str, salt: bytes = None) -> (str, str):
    if salt is None:
        salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 200_000)
    return binascii.hexlify(salt).decode('ascii'), binascii.hexlify(dk).decode('ascii')


def verify_password(stored_salt_hex: str, stored_hash_hex: str, password_attempt: str) -> bool:
    try:
        salt = binascii.unhexlify(stored_salt_hex.encode('ascii'))
        attempt_hash = hashlib.pbkdf2_hmac('sha256', password_attempt.encode('utf-8'), salt, 200_000)
        return binascii.hexlify(attempt_hash).decode('ascii') == stored_hash_hex
    except Exception:
        return False


def create_user(username: str, password: str, email: str = None) -> (bool, str):
    conn = get_db()
    try:
        salt_hex, hash_hex = hash_password(password)
        with conn:
            conn.execute(
                "INSERT INTO users (username, salt, pw_hash, email) VALUES (?, ?, ?, ?)",
                (username, salt_hex, hash_hex, email)
            )
        return True, "User created successfully."
    except sqlite3.IntegrityError:
        return False, "Username already exists."
    except Exception as e:
        return False, f"Error: {e}"
    finally:
        conn.close()


def authenticate(username: str, password: str) -> bool:
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT salt, pw_hash FROM users WHERE username = ?", (username,))
        row = cur.fetchone()
        conn.close()
        if row is None:
            return False
        stored_salt, stored_hash = row
        return verify_password(stored_salt, stored_hash, password)
    except Exception:
        return False


def get_user_email(username: str):
    try:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT email FROM users WHERE username = ?", (username,))
        row = cur.fetchone()
        conn.close()
        return row[0] if row else None
    except Exception:
        return None


def send_email_notification(to_email, subject, message):
    try:
        smtp_server = "smtp.gmail.com"
        smtp_port = 587

        sender_email = "thermomoitapp@gmail.com"
        sender_password = "mlroilmmhypyllhj"

        msg = MIMEText(message)
        msg['Subject'] = subject
        msg['From'] = sender_email
        msg['To'] = to_email

        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()
        server.login(sender_email, sender_password)
        server.sendmail(sender_email, to_email, msg.as_string())
        server.quit()
    except Exception as e:
        st.warning(f"Impossible d’envoyer l’email: {e}")


# -----------------------
# 🆕 Enregistrement des alertes
# -----------------------
def log_alert(username, capteur_id, alert_type, value, min_limit, max_limit, measure_time):
    """Enregistre une alerte dans la table alerts."""
    try:
        from datetime import datetime

        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")  # heure locale

        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO alerts (
                username, capteur_id, alert_type, value,
                min_limit, max_limit, measure_time, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                username,
                capteur_id,
                alert_type,
                float(value),
                float(min_limit),
                float(max_limit),
                str(measure_time),
                created_at,
            ),
        )
        conn.commit()
        conn.close()
    except Exception as e:
        st.warning(f"Impossible d'enregistrer l'alerte : {e}")


# -----------------------
# Sensor simulation
# -----------------------
def get_temperature():
    try:
        return round(random.uniform(18.0, 25.0), 1)
    except Exception:
        return 0.0


def get_humidity():
    try:
        return round(random.uniform(30.0, 60.0), 1)
    except Exception:
        return 0.0


# -----------------------
# Login / Signup
# -----------------------
if not st.session_state.logged_in:
    st.title("🔒 ThermoMoiT — Connexion")
    with st.form("login_form"):
        username = st.text_input("Nom d'utilisateur")
        password = st.text_input("Mot de passe", type="password")
        submitted = st.form_submit_button("Se connecter")
        if submitted:
            if authenticate(username, password):
                st.session_state.logged_in = True
                st.session_state.username = username

                email = get_user_email(username)
                if email:
                    send_email_notification(
                        email,
                        "✅ Connexion réussie",
                        f"Bonjour {username},\n\nVous venez de vous connecter à ThermoMoiT."
                    )
                st.rerun()
            else:
                st.error("Nom d'utilisateur ou mot de passe incorrect.")

    st.markdown("---")
    st.header("📝 Créer un compte")
    with st.form("signup_form"):
        new_user = st.text_input("Nom d'utilisateur", key="signup_username")
        new_pw = st.text_input("Mot de passe", type="password", key="signup_password")
        new_pw2 = st.text_input("Confirmez le mot de passe", type="password", key="signup_password2")
        new_email = st.text_input("Email (optionnel)", key="signup_email")
        create = st.form_submit_button("S'inscrire")
        if create:
            if not new_user or not new_pw:
                st.error("Veuillez remplir tous les champs.")
            elif new_pw != new_pw2:
                st.error("Les mots de passe ne correspondent pas.")
            else:
                ok, msg = create_user(new_user.strip(), new_pw, new_email.strip() or None)
                if ok:
                    st.success(msg + " Vous pouvez maintenant vous connecter.")
                else:
                    st.error(msg)

# -----------------------
# Dashboard and Navigation
# -----------------------
else:
    st.sidebar.title(f"Bienvenue, {st.session_state.username} 👋")

    if st.sidebar.button("Se déconnecter"):
        st.session_state.logged_in = False
        st.session_state.username = ""
        st.rerun()

    page = st.sidebar.selectbox(
        "Navigation",
        ["Tableau de bord", "Profile", "Historique", "Alertes"]  # 🆕 ajout "Alertes"
    )

    # -----------------------
    # Dashboard Page
    # -----------------------
    if page == "Tableau de bord":
        st.title("Tableau de bord")
        st.write("Bienvenue sur le tableau de bord.")

        # -----------------------
        # Fetch latest temperature & humidity from database
        # -----------------------
        db_file = "capteurs.db"
        temperature = None
        humidity = None

        if os.path.exists(db_file):
            try:
                conn = sqlite3.connect(db_file)
                cur = conn.cursor()
                # Fetch the latest measurement overall
                cur.execute("""
                    SELECT Température, Humidité
                    FROM mesures
                    ORDER BY DateHeure DESC
                    LIMIT 1
                """)
                row = cur.fetchone()
                if row:
                    temperature, humidity = row
                else:
                    temperature, humidity = 0.0, 0.0
                conn.close()
            except Exception as e:
                st.warning(f"Impossible de lire capteurs.db : {e}")
                temperature, humidity = 0.0, 0.0
        else:
            st.warning("La base de données est introuvable.")
            temperature, humidity = 0.0, 0.0

        conn = get_db()
        cur = conn.cursor()
        cur.execute("""SELECT email, temp_min_limit, temp_max_limit, humidity_min_limit, humidity_max_limit 
                       FROM users WHERE username=?""", (st.session_state.username,))
        row = cur.fetchone()
        conn.close()

        if row:
            email, temp_min, temp_max, hum_min, hum_max = row
            temp_min = temp_min if temp_min is not None else 18.0
            temp_max = temp_max if temp_max is not None else 24.0
            hum_min = hum_min if hum_min is not None else 30.0
            hum_max = hum_max if hum_max is not None else 60.0

        # --- Nouveau système d'alertes : capteurs 1 et 2, sans spam ---
        if email:
            if not os.path.exists(db_file):
                st.warning("La base de données des capteurs est introuvable pour la vérification des alertes.")
            else:
                try:
                    conn = sqlite3.connect(db_file)
                    cur = conn.cursor()

                    # On surveille uniquement les capteurs 1 et 2
                    for capteur_id in (1, 2):
                        # Clés dans session_state pour éviter le spam
                        temp_flag_key = f"temp_alert_active_{capteur_id}"
                        hum_flag_key = f"hum_alert_active_{capteur_id}"

                        if temp_flag_key not in st.session_state:
                            st.session_state[temp_flag_key] = False
                        if hum_flag_key not in st.session_state:
                            st.session_state[hum_flag_key] = False

                        cur.execute("""
                            SELECT Température, Humidité, DateHeure
                            FROM mesures
                            WHERE Capteur_ID = ?
                            ORDER BY DateHeure DESC
                            LIMIT 1
                        """, (capteur_id,))
                        capteur_row = cur.fetchone()
                        if not capteur_row:
                            continue

                        temp_capteur, hum_capteur, dt_mesure = capteur_row

                        # ---------- Alerte température ----------
                        temp_out_of_range = (temp_capteur < temp_min) or (temp_capteur > temp_max)
                        if temp_out_of_range:
                            # On envoie l'email seulement au moment où ça passe de "ok" à "hors limite"
                            if not st.session_state[temp_flag_key]:
                                send_email_notification(
                                    email,
                                    f"⚠️ Température hors limite - Capteur {capteur_id}",
                                    (
                                        f"Le capteur {capteur_id} a une température de {temp_capteur:.1f} °C.\n"
                                        f"Seuils utilisateur : {temp_min} - {temp_max} °C\n"
                                        f"Date/heure de la mesure : {dt_mesure}"
                                    )
                                )
                                # 🆕 Log de l'alerte température
                                log_alert(
                                    username=st.session_state.username,
                                    capteur_id=capteur_id,
                                    alert_type="temp",
                                    value=temp_capteur,
                                    min_limit=temp_min,
                                    max_limit=temp_max,
                                    measure_time=dt_mesure,
                                )
                                st.session_state[temp_flag_key] = True
                        else:
                            # Retour à la normale : on réarme l'alerte
                            st.session_state[temp_flag_key] = False

                        # ---------- Alerte humidité ----------
                        hum_out_of_range = (hum_capteur < hum_min) or (hum_capteur > hum_max)
                        if hum_out_of_range:
                            if not st.session_state[hum_flag_key]:
                                send_email_notification(
                                    email,
                                    f"⚠️ Humidité hors limite - Capteur {capteur_id}",
                                    (
                                        f"Le capteur {capteur_id} a une humidité de {hum_capteur:.1f} %.\n"
                                        f"Seuils utilisateur : {hum_min} - {hum_max} %\n"
                                        f"Date/heure de la mesure : {dt_mesure}"
                                    )
                                )
                                # 🆕 Log de l'alerte humidité
                                log_alert(
                                    username=st.session_state.username,
                                    capteur_id=capteur_id,
                                    alert_type="hum",
                                    value=hum_capteur,
                                    min_limit=hum_min,
                                    max_limit=hum_max,
                                    measure_time=dt_mesure,
                                )
                                st.session_state[hum_flag_key] = True
                        else:
                            st.session_state[hum_flag_key] = False

                    conn.close()
                except Exception as e:
                    st.warning(f"Erreur lors de la vérification des capteurs pour les alertes : {e}")

        # --- Rafraîchissement automatique toutes les 3 secondes ---
        st_autorefresh(interval=3000, key="refresh")

        # --- Base SQLite ---
        DB_PATH = "capteurs.db"

        def load_data():
            conn = sqlite3.connect(DB_PATH)
            df = pd.read_sql_query(
                "SELECT DateHeure, Capteur_ID, Température, Humidité FROM mesures ORDER BY DateHeure DESC",
                conn
            )
            conn.close()
            return df

        df = load_data()
        if df.empty:
            st.warning("Aucune donnée disponible.")
            st.stop()

        # --- Moyennes globales (dernière mesure de chaque capteur) ---
        df_sorted = df.sort_values("DateHeure")
        df_last_per_capteur = df_sorted.groupby("Capteur_ID").tail(1)

        if not df_last_per_capteur.empty:
            temp_moyenne = df_last_per_capteur["Température"].mean()
            hum_moyenne = df_last_per_capteur["Humidité"].mean()

            st.subheader("Valeurs moyennes")
            colA, colB = st.columns(2)
            with colA:
                st.metric("🌡️ Température", f"{temp_moyenne:.2f} °C")
            with colB:
                st.metric("💧 Humidité", f"{hum_moyenne:.2f} %")
        else:
            st.info("Impossible de calculer les moyennes (aucune mesure disponible).")

        # --- Sélection des capteurs persistante ---
        if "selected_capteurs" not in st.session_state:
            st.session_state.selected_capteurs = []

        capteurs = sorted(df["Capteur_ID"].unique())
        selected_capteurs = st.multiselect(
            "Sélectionnez les capteurs à afficher",
            capteurs,
            default=st.session_state.selected_capteurs or []
        )

        st.session_state.selected_capteurs = selected_capteurs
        if not selected_capteurs:
            st.warning("Sélectionnez au moins un capteur.")
            st.stop()

        # --- Affichage des valeurs actuelles ---
        st.subheader("📊 Valeurs actuelles")
        cols = st.columns(len(selected_capteurs))
        for i, cid in enumerate(selected_capteurs):
            df_c = df[df["Capteur_ID"] == cid].sort_values("DateHeure")
            latest = df_c.iloc[-1]
            with cols[i]:
                st.metric(label=f"Capteur {cid} - Température", value=f"{latest['Température']:.2f} °C")
                st.metric(label=f"Capteur {cid} - Humidité", value=f"{latest['Humidité']:.2f} %")

        st.markdown("---")

        # --- Graphiques type oscilloscope (dernières 50 mesures) ---
        st.subheader("📈 Graphiques temps réel (dernières 50 mesures)")
        col1, col2 = st.columns(2)

        # Température
        with col1:
            fig_temp, ax_temp = plt.subplots(figsize=(8, 4))
            for cid in selected_capteurs:
                df_c = df[df["Capteur_ID"] == cid].sort_values("DateHeure").tail(50)
                if df_c.empty:
                    continue
                # X = 1, 2, 3, ..., N (N ≤ 50)
                x = range(1, len(df_c) + 1)
                ax_temp.plot(x, df_c["Température"], label=f"Capteur {cid}")
            ax_temp.set_xlabel("Numéro de mesure")
            ax_temp.set_ylabel("Température (°C)")
            ax_temp.set_title("Évolution de la Température (50 dernières mesures)")
            ax_temp.legend()
            ax_temp.grid(True)
            st.pyplot(fig_temp)
        
        buf = io.BytesIO()
        fig_temp.savefig(buf, format="png")
        buf.seek(0)
        st.download_button(
            label="Télécharger le graphique Température",
            data=buf,
            file_name="temperature.png",
            mime="image/png",
            key="download_temp_dashboard"
        )

        # Humidité
        with col2:
            fig_hum, ax_hum = plt.subplots(figsize=(8, 4))
            for cid in selected_capteurs:
                df_c = df[df["Capteur_ID"] == cid].sort_values("DateHeure").tail(50)
                if df_c.empty:
                    continue
                x = range(1, len(df_c) + 1)
                ax_hum.plot(x, df_c["Humidité"], linestyle="--", label=f"Capteur {cid}")
            ax_hum.set_xlabel("Numéro de mesure")
            ax_hum.set_ylabel("Humidité (%)")
            ax_hum.set_title("Évolution de l'Humidité (50 dernières mesures)")
            ax_hum.legend()
            ax_hum.grid(True)
            st.pyplot(fig_hum)

        buf = io.BytesIO()
        fig_hum.savefig(buf, format="png")
        buf.seek(0)
        st.download_button(
            label="Télécharger le graphique Humidité",
            data=buf,
            file_name="humidite.png",
            mime="image/png",
            key="download_hum_dashboard"
        )

    # -----------------------
    # Profile Page
    # -----------------------
    elif page == "Profile":
        st.title("⚙️ Profile Settings")
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT email, temp_min_limit, temp_max_limit, humidity_min_limit, humidity_max_limit "
                    "FROM users WHERE username = ?", (st.session_state.username,))
        row = cur.fetchone()
        conn.close()

        email_val = row[0] if row else ""
        temp_min_val = row[1] if row and row[1] is not None else 18.0
        temp_max_val = row[2] if row and row[2] is not None else 24.0
        humidity_min_val = row[3] if row and row[3] is not None else 30.0
        humidity_max_val = row[4] if row and row[4] is not None else 60.0

        with st.form("profile_form"):
            email_input = st.text_input("Email", value=email_val)
            temp_min_input = st.number_input("Température minimale (°C)", value=temp_min_val)
            temp_max_input = st.number_input("Température maximale (°C)", value=temp_max_val)
            humidity_min_input = st.number_input("Humidité minimale (%)", value=humidity_min_val)
            humidity_max_input = st.number_input("Humidité maximale (%)", value=humidity_max_val)
            submit = st.form_submit_button("Sauvegarder")
            if submit:
                try:
                    conn = get_db()
                    cur = conn.cursor()
                    cur.execute(
                        "UPDATE users SET email = ?, temp_min_limit = ?, temp_max_limit = ?, "
                        "humidity_min_limit = ?, humidity_max_limit = ? WHERE username = ?",
                        (email_input.strip(), temp_min_input, temp_max_input,
                         humidity_min_input, humidity_max_input, st.session_state.username)
                    )
                    conn.commit()
                    conn.close()
                    st.success("Paramètres mis à jour !")
                except Exception as e:
                    st.error(f"Impossible de sauvegarder : {e}")

    # -----------------------
    # History Page
    # -----------------------
    elif page == "Historique":
        st.title("Graphiques Température & Humidité des Capteurs (Historique)")

        db_file = "capteurs.db"
        if not os.path.exists(db_file):
            st.warning("La base de données 'capteurs.db' est introuvable.")
        else:
            try:
                conn = sqlite3.connect(db_file)
                df = pd.read_sql_query(
                    "SELECT DateHeure, Capteur_ID, Température, Humidité FROM mesures ORDER BY DateHeure",
                    conn,
                    parse_dates=["DateHeure"]
                )
                conn.close()
            except Exception as e:
                st.error(f"Erreur lors de la lecture de la base SQLite : {e}")
                st.stop()

            if not df.empty:
                # S'assure que DateHeure est bien au format datetime
                df["DateHeure"] = pd.to_datetime(df["DateHeure"], errors="coerce")

                capteurs = sorted(df["Capteur_ID"].unique())

                # -------- FORMULAIRE : les graphes ne se mettent à jour qu'au clic --------
                with st.form("history_form"):
                    # Aucun capteur sélectionné par défaut
                    selection = st.multiselect(
                        "Capteurs à afficher",
                        capteurs,
                        default=[]
                    )

                    # Par défaut : aujourd'hui de minuit à maintenant
                    now = datetime.now()
                    start_default_date = now.date()
                    start_default_time = now.replace(
                        hour=0, minute=0, second=0, microsecond=0
                    ).time()
                    end_default_date = now.date()
                    end_default_time = now.replace(microsecond=0).time()

                    date_debut = st.date_input(
                        "Date de début",
                        value=start_default_date,
                        key="hist_start_date"
                    )
                    heure_debut = st.time_input(
                        "Heure de début",
                        value=start_default_time,
                        key="hist_start_time"
                    )

                    date_fin = st.date_input(
                        "Date de fin",
                        value=end_default_date,
                        key="hist_end_date"
                    )
                    heure_fin = st.time_input(
                        "Heure de fin",
                        value=end_default_time,
                        key="hist_end_time"
                    )

                    appliquer = st.form_submit_button("Actualiser l'historique")

                # Si l'utilisateur n'a pas encore cliqué sur le bouton, on arrête là
                if not appliquer:
                    st.info("Choisissez les capteurs et la période, puis cliquez sur « Actualiser l'historique ».")
                    st.stop()

                if not selection:
                    st.warning("Sélectionnez au moins un capteur.")
                    st.stop()

                # 🔍 Last measurement timestamp for the selected capteurs
                df_sel = df[df["Capteur_ID"].isin(selection)]

                if df_sel.empty:
                    st.info("Aucune mesure trouvée pour les capteurs sélectionnés.")
                else:
                    last_by_capteur = df_sel.groupby("Capteur_ID")["DateHeure"].max()
                    for cid, last_time in last_by_capteur.items():
                        st.success(f"Capteur {cid} — dernière mesure : {last_time}")

                debut = datetime.combine(date_debut, heure_debut)
                fin = datetime.combine(date_fin, heure_fin)

                if fin < debut:
                    st.error("La date/heure de fin doit être après la date/heure de début.")
                    st.stop()

                # --- Filtrage selon capteurs + plage de dates/heure ---
                df_filtré = df[
                    (df["Capteur_ID"].isin(selection)) &
                    (df["DateHeure"] >= debut) &
                    (df["DateHeure"] <= fin)
                ]

                # --- Télécharger les données sur 7 jours (OPTIONNEL, indépendant du filtre) ---
                seven_days_ago = datetime.now() - timedelta(days=7)
                df_7jours = df[df["DateHeure"] >= seven_days_ago]

                excel_buf = io.BytesIO()
                with pd.ExcelWriter(excel_buf, engine='xlsxwriter') as writer:
                    df_7jours.to_excel(writer, index=False, sheet_name="Données")
                excel_buf.seek(0)

                st.download_button(
                    label="Télécharger les données (Dernier 7 jours)",
                    data=excel_buf,
                    file_name="donnees_7jours.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="download_excel_history"
                )

                if not df_filtré.empty:
                    # Afficher la vraie plage trouvée (pour comprendre si le problème vient des données)
                    st.caption(
                        f"Données affichées de {df_filtré['DateHeure'].min()} à {df_filtré['DateHeure'].max()}."
                    )

                    # --------- Graphique Température ---------
                    fig_temp, ax_temp = plt.subplots(figsize=(12, 5))
                    for cid in selection:
                        data = df_filtré[df_filtré["Capteur_ID"] == cid]
                        if data.empty:
                            continue
                        ax_temp.plot(data["DateHeure"], data["Température"], label=f"C{cid}")
                    ax_temp.set_xlabel("Date/Heure")
                    ax_temp.set_ylabel("Température (°C)")
                    ax_temp.set_title("Évolution de la Température (Filtrée)")
                    ax_temp.legend()
                    ax_temp.grid(True)
                    st.pyplot(fig_temp)

                    buf_temp = io.BytesIO()
                    fig_temp.savefig(buf_temp, format="png")
                    buf_temp.seek(0)
                    st.download_button(
                        label="Télécharger le graphique Température",
                        data=buf_temp,
                        file_name="temperature_history.png",
                        mime="image/png",
                        key="download_temp_history"
                    )

                    # --------- Graphique Humidité ---------
                    fig_hum, ax_hum = plt.subplots(figsize=(12, 5))
                    for cid in selection:
                        data = df_filtré[df_filtré["Capteur_ID"] == cid]
                        if data.empty:
                            continue
                        ax_hum.plot(data["DateHeure"], data["Humidité"], linestyle="--", label=f"C{cid}")
                    ax_hum.set_xlabel("Date/Heure")
                    ax_hum.set_ylabel("Humidité (%)")
                    ax_hum.set_title("Évolution de l'Humidité (Filtrée)")
                    ax_hum.legend()
                    ax_hum.grid(True)
                    st.pyplot(fig_hum)

                    buf_hum = io.BytesIO()
                    fig_hum.savefig(buf_hum, format="png")
                    buf_hum.seek(0)
                    st.download_button(
                        label="Télécharger le graphique Humidité",
                        data=buf_hum,
                        file_name="humidite_history.png",
                        mime="image/png",
                        key="download_hum_history"
                    )
                else:
                    st.warning("Aucune donnée pour les capteurs sélectionnés ou la plage choisie.")
            else:
                st.warning("La base capteurs.db est vide.")

    # -----------------------
    # 🆕 Alertes Page
    # -----------------------
    elif page == "Alertes":
        st.title("📨 Historique des alertes")

        conn = get_db()
        cur = conn.cursor()
        cur.execute("""
            SELECT capteur_id, alert_type, value, min_limit, max_limit, measure_time, created_at
            FROM alerts
            WHERE username = ?
            ORDER BY created_at DESC
            LIMIT 200
        """, (st.session_state.username,))
        rows = cur.fetchall()
        conn.close()

        if not rows:
            st.info("Aucune alerte enregistrée pour l'instant.")
        else:
            df_alerts = pd.DataFrame(
                rows,
                columns=[
                    "Capteur",
                    "Type",
                    "Valeur",
                    "Seuil min",
                    "Seuil max",
                    "Date mesure",
                    "Date envoi alerte",
                ],
            )

            # Rendre le type plus lisible
            df_alerts["Type"] = df_alerts["Type"].map(
                {"temp": "Température", "hum": "Humidité"}
            ).fillna(df_alerts["Type"])

            st.dataframe(df_alerts, use_container_width=True)