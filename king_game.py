from streamlit_autorefresh import st_autorefresh

import streamlit as st
import sqlite3
import pandas as pd
from collections import Counter

st.set_page_config(page_title="King of Diamonds Arena", layout="wide")

# ---------------- DATABASE ----------------

conn = sqlite3.connect("game.db", check_same_thread=False)
c = conn.cursor()

c.execute("""
CREATE TABLE IF NOT EXISTS players(
name TEXT PRIMARY KEY,
points INTEGER,
choice INTEGER,
active INTEGER,
king INTEGER
)
""")

c.execute("""
CREATE TABLE IF NOT EXISTS game(
started INTEGER
)
""")

c.execute("""
CREATE TABLE IF NOT EXISTS log(
text TEXT
)
""")

conn.commit()

# init game state
if pd.read_sql("SELECT * FROM game", conn).empty:
    c.execute("INSERT INTO game VALUES (0)")
    conn.commit()

# ---------------- FUNCTIONS ----------------

def get_players():
    return pd.read_sql("SELECT * FROM players", conn)

def get_active():
    df = get_players()
    return df[df["active"] == 1]

def get_started():
    return pd.read_sql("SELECT started FROM game",conn)["started"][0]

def set_started(val):
    c.execute("UPDATE game SET started=?",(val,))
    conn.commit()

def reset_choices():
    c.execute("UPDATE players SET choice=NULL")
    conn.commit()

def add_log(t):
    c.execute("INSERT INTO log VALUES (?)",(t,))
    conn.commit()

def get_log():
    return pd.read_sql("SELECT * FROM log",conn)

# ---------------- RULES ----------------

def show_rules(n,started):

    if not started:
        st.info("Žaidimas dar neprasidėjo. Admin turi paspausti START GAME.")
        return

    st.subheader("RAUNDO TAISYKLĖS")

    st.write("✅ **Pagrindinė taisyklė**")
    st.write("Pasirinkite skaičių [0-100]")
    st.write("Tikslas — skaičius arčiausiai **0.8 × vidurkio**")

    if n <= 4:
        st.write("")
        st.write("⚠️ **Papildoma taisyklė (4 žaidėjai)**")
        st.write("Jei du ar daugiau pasirenka tą patį skaičių")
        st.write("jie **diskvalifikuojami ir praranda 1 tašką**")

    if n <= 3:
        st.write("")
        st.write("🔥 **Papildoma taisyklė (3 žaidėjai)**")
        st.write("Jei vienas pataiko tikslų skaičių")
        st.write("visi kiti **praranda 2 taškus**")

    if n <= 2:
        st.write("")
        st.write("👑 **Finalo taisyklė (2 žaidėjai)**")
        st.write("Jei vienas pasirenka **0**, o kitas **100**")
        st.write("laimi **100**")

# ---------------- TITLE ----------------

st.title("♦ KING OF DIAMONDS ARENA ♦")

st_autorefresh(interval=2000, key="refresh")

# ---------------- LOGIN ----------------

with st.sidebar:

    role = st.selectbox("Role",["Player","Admin"])
    name = st.text_input("Name")

    if st.button("Join"):

        players = get_players()

        if role == "Player":

            if len(players) >= 5:
                st.error("Max 5 players")

            elif name in players["name"].values:
                st.warning("Name already used")

            else:

                c.execute("""
                INSERT INTO players VALUES (?,?,?,?,?)
                """,(name,0,None,1,0))

                conn.commit()

                st.success("Joined")

        if role == "Admin":
            st.success("Admin mode")

# ---------------- GAME STATE ----------------

players = get_players()
active = get_active()
started = get_started()

n_active = len(active)

show_rules(n_active,started)

# ---------------- PLAYER UI ----------------

if role == "Player" and name in players["name"].values:

    p = players[players["name"]==name].iloc[0]

    if p["active"] == 0:
        st.error("Jūs iškritote iš žaidimo")

    else:

        king_tag = ""

        if p["king"] == 1:
            king_tag = " 👑 KARALIUS"

        st.subheader(name + king_tag)

        st.write("Taškai:",p["points"])

        if not started:
            st.warning("Žaidimas dar neprasidėjo")

        else:

            if p["choice"] is not None:
                st.success("Jūs jau pasirinkote skaičių")

            else:

                st.write("Pasirinkite skaičių")

                for i in range(0,101,10):

                    cols = st.columns(10)

                    for j in range(10):

                        num = i+j

                        if num <=100:

                            if cols[j].button(str(num),key=f"{name}{num}"):

                                c.execute("""
                                UPDATE players
                                SET choice=?
                                WHERE name=?
                                """,(num,name))

                                conn.commit()

                                st.success(f"Pasirinkta {num}")

# ---------------- ADMIN PANEL ----------------

if role == "Admin":

    st.header("Admin panel")

    st.subheader("Players")

    st.table(players[["name","points","active","king"]])

    # choose king

    if players["king"].sum()==0 and len(players)>0:

        king = st.selectbox("Choose king",players["name"])

        if st.button("Set King"):

            c.execute("UPDATE players SET king=0")
            c.execute("UPDATE players SET king=1 WHERE name=?",(king,))
            conn.commit()

            st.success("King selected")

    # start game

    if not started and len(players)==5:

        if st.button("START GAME"):

            set_started(1)
            st.rerun()

    # calculate round

    if started:

        st.subheader("Round control")

        if st.button("CALCULATE ROUND"):

            active = get_active()

            if active["choice"].isnull().any():

                st.warning("Not all players answered")

            else:

                choices = dict(zip(active["name"],active["choice"]))

                avg = sum(choices.values())/len(choices)

                target = round(avg*0.8,2)

                penalized=[]
                winner=None
                loss=1

                if len(active)==4:

                    counts=Counter(choices.values())

                    for n,v in choices.items():
                        if counts[v]>1:
                            penalized.append(n)

                if len(active)==2:

                    names=list(choices.keys())

                    c1=choices[names[0]]
                    c2=choices[names[1]]

                    if c1==0 and c2==100:
                        winner=names[1]

                    if c2==0 and c1==100:
                        winner=names[0]

                if winner is None:

                    valid={n:v for n,v in choices.items() if n not in penalized}

                    winner=min(valid,key=lambda n:abs(valid[n]-target))

                if len(active)==3 and choices[winner]==target:
                    loss=2

                for n in choices:

                    if n!=winner or n in penalized:

                        c.execute("""
                        UPDATE players
                        SET points = points - ?
                        WHERE name=?
                        """,(loss,n))

                c.execute("""
                UPDATE players
                SET active=0
                WHERE points <= -10
                """)

                reset_choices()

                add_log(f"Target {target} | Winner {winner}")

                conn.commit()

                st.rerun()

    # reset

    if st.button("RESET GAME"):

        c.execute("DELETE FROM players")
        c.execute("DELETE FROM log")
        c.execute("UPDATE game SET started=0")

        conn.commit()

        st.rerun()

# ---------------- HISTORY ----------------

st.divider()

st.subheader("Game history")

logs=get_log()

for l in logs[::-1]["text"]:
    st.write(l)
