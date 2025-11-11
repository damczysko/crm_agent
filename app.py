import streamlit as st
import sqlite3
import pandas as pd
import hashlib
import datetime as dt
import altair as alt
from contextlib import contextmanager

# ---------------------------------------------------------
# KONFIGURACJA UI
# ---------------------------------------------------------
st.set_page_config(page_title="Panel Agenta – Kampanie", page_icon="📊", layout="wide")

PRIMARY = "#FF7A00"
BG_DARK = "#121212"
CARD_BG = "#1E1E1E"
TEXT_COLOR = "#EAEAEA"

st.markdown(f"""
<style>
body, .stApp {{
    background-color: {BG_DARK};
    color: {TEXT_COLOR};
}}
div[data-testid="stMetricValue"] {{
    color: {PRIMARY};
}}
.metric-card {{
    background: {CARD_BG};
    border-radius: 12px;
    padding: 14px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.4);
}}
h1, h2, h3, h4, h5, h6 {{
    color: {PRIMARY};
}}
.stButton>button {{
    background-color: {PRIMARY};
    color: white;
    border-radius: 8px;
    border: none;
    font-weight: bold;
}}
.option-card {{
    background: {CARD_BG};
    border-radius: 16px;
    padding: 25px;
    text-align: center;
    box-shadow: 0 2px 10px rgba(0,0,0,0.4);
    cursor: pointer;
    transition: all 0.2s ease-in-out;
}}
.option-card:hover {{
    transform: scale(1.03);
    background: #1b1b1b;
}}
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------
# BAZA DANYCH
# ---------------------------------------------------------
DB_PATH = "campaign.db"

@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    yield conn
    conn.commit()
    conn.close()

def init_db():
    with get_conn() as conn:
        c = conn.cursor()
        c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            username TEXT UNIQUE NOT NULL,
            email TEXT,
            pass_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
        c.execute("""
        CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            day_date TEXT NOT NULL,
            sms_sent INTEGER DEFAULT 0,
            sms_replies INTEGER DEFAULT 0,
            emails_sent INTEGER DEFAULT 0,
            email_replies INTEGER DEFAULT 0,
            calls_planned INTEGER DEFAULT 0,
            calls_no_answer INTEGER DEFAULT 0,
            calls_answered INTEGER DEFAULT 0,
            meetings_set INTEGER DEFAULT 0,
            meetings_held INTEGER DEFAULT 0,
            applications_written INTEGER DEFAULT 0,
            ape_life REAL DEFAULT 0,
            ape_gop REAL DEFAULT 0,
            UNIQUE(user_id, day_date)
        );
        """)
init_db()

# ---------------------------------------------------------
# FUNKCJE POMOCNICZE
# ---------------------------------------------------------
def hash_pw(pw): return hashlib.sha256(f"nn_salt_v4:{pw}".encode()).hexdigest()

def authenticate(username, password):
    with get_conn() as conn:
        cur = conn.execute("SELECT id, full_name, username, email, pass_hash FROM users WHERE username=?", (username.lower(),))
        row = cur.fetchone()
    if not row: return None
    if row[4] == hash_pw(password):
        return {"id": row[0], "full_name": row[1], "username": row[2], "email": row[3]}
    return None

def create_user(full_name, username, email, password):
    try:
        with get_conn() as conn:
            conn.execute("INSERT INTO users(full_name, username, email, pass_hash, created_at) VALUES (?,?,?,?,?)",
                         (full_name, username.lower(), email, hash_pw(password), dt.datetime.utcnow().isoformat()))
        return True, "Konto utworzone. Możesz się zalogować."
    except sqlite3.IntegrityError:
        return False, "Użytkownik już istnieje."

def upsert_entry(user_id, day_date, data):
    with get_conn() as conn:
        cols = ",".join([f"{k}=?" for k in data.keys()])
        vals = list(data.values())
        cur = conn.execute("SELECT id FROM entries WHERE user_id=? AND day_date=?", (user_id, day_date))
        if cur.fetchone():
            conn.execute(f"UPDATE entries SET {cols} WHERE user_id=? AND day_date=?", (*vals, user_id, day_date))
        else:
            fields = ",".join(data.keys())
            qmarks = ",".join(["?"]*len(data))
            conn.execute(f"INSERT INTO entries(user_id, day_date, {fields}) VALUES (?,?,{qmarks})", (user_id, day_date, *vals))

def load_entries(user_id):
    with get_conn() as conn:
        df = pd.read_sql_query("SELECT * FROM entries WHERE user_id=?", conn, params=[user_id])
    if df.empty:
        return pd.DataFrame()
    df["day_date"] = pd.to_datetime(df["day_date"])
    return df

def load_team_stats():
    with get_conn() as conn:
        query = """
        SELECT u.full_name,
               SUM(e.sms_sent) AS sms_sent,
               SUM(e.sms_replies) AS sms_replies,
               SUM(e.calls_answered) AS calls_answered,
               SUM(e.meetings_set) AS meetings_set,
               SUM(e.meetings_held) AS meetings_held,
               SUM(e.applications_written) AS wnioski,
               SUM(e.ape_life) AS ape_life,
               SUM(e.ape_gop) AS ape_gop
        FROM users u
        LEFT JOIN entries e ON e.user_id = u.id
        GROUP BY u.id
        """
        return pd.read_sql_query(query, conn)

# ---------------------------------------------------------
# AUTORYZACJA
# ---------------------------------------------------------
def sidebar_auth():
    st.sidebar.title("👤 Profil agenta")
    if "user" not in st.session_state:
        tab_login, tab_reg = st.sidebar.tabs(["🔑 Zaloguj", "🆕 Rejestracja"])

        with tab_login:
            u = st.text_input("Nazwa użytkownika", key="login_user")
            p = st.text_input("Hasło", type="password", key="login_pass")
            if st.button("Zaloguj"):
                user = authenticate(u, p)
                if user:
                    st.session_state.user = user
                    st.rerun()
                else:
                    st.error("Błędny login lub hasło")

        with tab_reg:
            full = st.text_input("Imię i nazwisko", key="reg_name")
            u2 = st.text_input("Nazwa użytkownika", key="reg_user")
            em = st.text_input("E-mail (opcjonalnie)", key="reg_email")
            p1 = st.text_input("Hasło", type="password", key="reg_pass1")
            p2 = st.text_input("Powtórz hasło", type="password", key="reg_pass2")
            if st.button("Utwórz konto"):
                if not full or not u2 or not p1:
                    st.warning("Uzupełnij wszystkie pola")
                elif p1 != p2:
                    st.error("Hasła nie są identyczne")
                else:
                    ok, msg = create_user(full, u2, em, p1)
                    (st.success if ok else st.error)(msg)
    else:
        u = st.session_state.user
        st.sidebar.markdown(f"**{u['full_name']}**  \n`@{u['username']}`")
        if st.sidebar.button("🚪 Wyloguj"):
            st.session_state.pop("user")
            st.rerun()

sidebar_auth()
if "user" not in st.session_state:
    st.stop()

user = st.session_state.user

# ---------------------------------------------------------
# MENU GŁÓWNE
# ---------------------------------------------------------
if "mode" not in st.session_state:
    st.title(f"🧭 Witaj, {user['full_name']}!")
    st.subheader("Wybierz metodę pracy kampanii:")

    c1, c2 = st.columns(2)
    c3, c4 = st.columns(2)

    if c1.button("🔸 Metoda 3xPush (SMS + E-mail + Telefon)", use_container_width=True):
        st.session_state.mode = "3xpush"
        st.rerun()
    if c2.button("📥 Platforma Leadów", use_container_width=True):
        st.session_state.mode = "lead"
        st.rerun()
    if c3.button("📞 Cold Calle (na zimno)", use_container_width=True):
        st.session_state.mode = "cold"
        st.rerun()
    if c4.button("🤝 Rekomendacje", use_container_width=True):
        st.session_state.mode = "recommend"
        st.rerun()

# ---------------------------------------------------------
# TRYBY PRACY
# ---------------------------------------------------------
else:
    mode = st.session_state.mode

    if mode == "3xpush":
        st.title("🔸 Metoda 3xPush – Raport i efektywność")

        # --- tu wstawiony cały Twój kod dashboardu ---
        # ---------------------------------------------------------
        today = dt.date.today()
        with st.form("entry_form"):
            st.subheader("➕ Wprowadź dane dnia")
            d = st.date_input("Data", value=today)
            fields = {
                "sms_sent": st.number_input("Wysłane SMS", 0),
                "sms_replies": st.number_input("Odpowiedzi na SMS", 0),
                "emails_sent": st.number_input("Wysłane maile", 0),
                "email_replies": st.number_input("Odpowiedzi na maile", 0),
                "calls_planned": st.number_input("Telefony zaplanowane", 0),
                "calls_no_answer": st.number_input("Nie odebrał", 0),
                "calls_answered": st.number_input("Odebrał", 0),
                "meetings_set": st.number_input("Umówione spotkania", 0),
                "meetings_held": st.number_input("Odbyte spotkania", 0),
                "applications_written": st.number_input("Spisane wnioski", 0),
                "ape_life": st.number_input("APE LIFE", 0.0, step=100.0),
                "ape_gop": st.number_input("APE GOP", 0.0, step=100.0)
            }
            if st.form_submit_button("💾 Zapisz"):
                upsert_entry(user["id"], d.isoformat(), fields)
                st.success("Zapisano dane")
                st.rerun()

        df = load_entries(user["id"])
        if df.empty:
            st.info("Brak danych")
        else:
            totals = df.sum(numeric_only=True)
            st.subheader("📈 Raport i wskaźniki")
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("SMS → Odpowiedzi", f"{totals['sms_replies']/max(1,totals['sms_sent'])*100:.1f}%")
            col2.metric("Telefony odebrane", int(totals["calls_answered"]))
            col3.metric("Spotkania odbyte", int(totals["meetings_held"]))
            col4.metric("Wnioski", int(totals["applications_written"]))

            df["day_date"] = pd.to_datetime(df["day_date"])
            df["APE LIFE kumul."] = df["ape_life"].cumsum()
            df["APE GOP kumul."] = df["ape_gop"].cumsum()

            tab1, tab2, tab3 = st.tabs(["📅 Trend APE", "🔻 Lejek", "📊 Struktura kontaktu"])

            with tab1:
                chart = alt.Chart(df.melt(id_vars="day_date", value_vars=["APE LIFE kumul.","APE GOP kumul."],
                                        var_name="Rodzaj", value_name="Wartość")).mark_line(point=True).encode(
                    x="day_date:T", y="Wartość:Q", color="Rodzaj:N"
                ).properties(height=300)
                st.altair_chart(chart, use_container_width=True)

            with tab2:
                funnel_df = pd.DataFrame({
                    "Etap": ["SMS wysłane","Odp. SMS","Telefony odebrane","Umówione spotkania","Spotkania odbyte","Wnioski"],
                    "Liczba": [totals["sms_sent"], totals["sms_replies"], totals["calls_answered"], totals["meetings_set"], totals["meetings_held"], totals["applications_written"]]
                })
                funnel_chart = alt.Chart(funnel_df).mark_bar(color=PRIMARY).encode(
                    x="Liczba:Q", y=alt.Y("Etap:N", sort=list(reversed(funnel_df["Etap"].tolist()))),
                    tooltip=["Etap","Liczba"]
                ).properties(height=320)
                st.altair_chart(funnel_chart, use_container_width=True)

            with tab3:
                comm_df = pd.DataFrame({
                    "Kanał": ["SMS","E-mail","Telefon"],
                    "Aktywność": [totals["sms_sent"], totals["emails_sent"], totals["calls_planned"]]
                })
                pie = alt.Chart(comm_df).mark_arc(innerRadius=50).encode(
                    theta="Aktywność:Q", color=alt.Color("Kanał:N", scale=alt.Scale(scheme="oranges")),
                    tooltip=["Kanał","Aktywność"]
                )
                st.altair_chart(pie, use_container_width=True)

            st.subheader("🏆 Ranking agentów")
            rank_df = load_team_stats()
            if not rank_df.empty:
                rank_df["Skuteczność spotkań (%)"] = (rank_df["wnioski"]/rank_df["meetings_held"]*100).fillna(0).round(1)
                rank_df["Konwersja tel→spotkanie (%)"] = (rank_df["meetings_set"]/rank_df["calls_answered"]*100).fillna(0).round(1)
                rank_df = rank_df.sort_values(by="ape_gop", ascending=False)
                st.dataframe(rank_df, use_container_width=True)

        st.markdown("---")
        if st.button("⬅️ Powrót do menu głównego"):
            del st.session_state.mode
            st.rerun()

    elif mode == "lead":
        st.header("📥 Platforma Leadów")
        st.markdown("""
        Pracujesz z klientami z formularzy online.  
        🔹 **Cel:** kontakt w ciągu 5 minut, zanim zrobi to konkurencja.
        """)
        if st.button("⬅️ Powrót"):
            del st.session_state.mode
            st.rerun()

    elif mode == "cold":
        st.header("📞 Cold Calle (Zimne telefony)")
        st.markdown("""
        Klasyczne pozyskanie klientów „na zimno”.  
        🔸 Zasada: minimum 30 rozmów dziennie.  
        🧠 Cel: odkrycie potrzeb, nie sprzedaż.
        """)
        if st.button("⬅️ Powrót"):
            del st.session_state.mode
            st.rerun()

    elif mode == "recommend":
        st.header("🤝 Rekomendacje i polecenia")
        st.markdown("""
        Najcieplejsze źródło klientów.  
        🔸 Zapytaj:  
        > „Czy masz kogoś, komu mógłbym pomóc tak jak Tobie?”  
        """)
        if st.button("⬅️ Powrót"):
            del st.session_state.mode
            st.rerun()
