from flask import Flask, jsonify, render_template, request
import sqlite3
import json
from datetime import datetime
import math

app = Flask(__name__)

# =========================
# DATABASE INITIALIZATION
# =========================

def init_db():
    con = sqlite3.connect("track.db")
    cur = con.cursor()

    # Bus route table
    cur.execute('''
    CREATE TABLE IF NOT EXISTS buses(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT,
        bus_no TEXT,
        start_location TEXT,
        stops TEXT,
        destination TEXT
    )
    ''')

    # Bus GPS location table
    cur.execute('''
    CREATE TABLE IF NOT EXISTS bus_location(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bus_no TEXT,
        lat REAL,
        lon REAL,
        time DATETIME
    )
    ''')

    con.commit()
    con.close()

init_db()

# =========================
# HOME PAGE
# =========================

@app.route("/")
def home():
    return render_template("index.html")


# =========================
# DRIVER PAGE
# =========================

@app.route("/driver")
def driver():
    return render_template("driver.html")


# =========================
# ADMIN PAGE
# =========================

@app.route("/admin")
def admin():
    return render_template("admin.html")


# =========================
# ADD BUS ROUTE (ADMIN)
# =========================

@app.route("/add_bus", methods=["POST"])
def add_bus():

    data = request.json

    type = data["type"]
    bus_no = data["busNo"]
    start = data["start"]
    stops = json.dumps(data["stops"])
    destination = data["destination"]

    con = sqlite3.connect("track.db")
    cur = con.cursor()

    cur.execute('''
    INSERT INTO buses(type,bus_no,start_location,stops,destination)
    VALUES(?,?,?,?,?)
    ''',(type,bus_no,start,stops,destination))

    con.commit()
    con.close()

    return jsonify({"message":"Bus added successfully"})


# =========================
# GET ALL BUSES
# =========================

@app.route("/buses")
def get_buses():

    con = sqlite3.connect("track.db")
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    buses = cur.execute("SELECT * FROM buses").fetchall()

    result = []

    for bus in buses:
        result.append({
            "bus_no": bus["bus_no"],
            "type": bus["type"],
            "start": bus["start_location"],
            "stops": json.loads(bus["stops"]),
            "destination": bus["destination"]
        })

    con.close()

    return jsonify(result)


# =========================
# SEARCH BUS BY ROUTE
# =========================

@app.route("/search_bus", methods=["POST"])
def search_bus():

    data = request.json
    start = data["start"]
    destination = data["destination"]

    con = sqlite3.connect("track.db")
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    buses = cur.execute("SELECT * FROM buses").fetchall()

    matched = []

    for bus in buses:

        stops = json.loads(bus["stops"])
        route = [bus["start_location"]]
        for s in stops:
            route.append(s["name"])
        route.append(bus["destination"])
        if start in route and destination in route:

            if route.index(start) < route.index(destination):

                matched.append({
                    "bus_no": bus["bus_no"],
                    "type": bus["type"]
                })

    con.close()

    return jsonify(matched)


# =========================
# UPDATE BUS GPS LOCATION
# =========================

@app.route("/update_location", methods=["POST"])
def update_location():

    data = request.json

    bus_no = data["bus_no"]
    lat = float(data["lat"])
    lon = float(data["lon"])

    con = sqlite3.connect("track.db")
    cur = con.cursor()

    cur.execute('''
    INSERT INTO bus_location(bus_no,lat,lon,time)
    VALUES(?,?,?,?)
    ''',(bus_no,lat,lon,datetime.now()))

    con.commit()
    con.close()

    return jsonify({"status":"location updated"})


# =========================
# GET LIVE BUS LOCATION
# =========================

@app.route("/bus_location/<bus_no>")
def bus_location(bus_no):

    con = sqlite3.connect("track.db")
    cur = con.cursor()

    cur.execute("""
    SELECT lat,lon FROM bus_location
    WHERE bus_no=?
    ORDER BY id DESC
    LIMIT 1
    """,(bus_no,))

    row = cur.fetchone()

    con.close()

    if row:
        return jsonify({
            "lat":row[0],
            "lon":row[1]
        })
    else:
        return jsonify({"error":"No location found"})
@app.route("/bus/<bus_no>")
def bus_details(bus_no):

    con = sqlite3.connect("track.db")
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    bus = cur.execute(
        "SELECT * FROM buses WHERE bus_no=?",
        (bus_no,)
    ).fetchone()

    con.close()

    if bus:

        return render_template(
            "bus_details.html",
            bus_no=bus["bus_no"],
            type=bus["type"],
            start=bus["start_location"],
            stops=json.loads(bus["stops"]),
            destination=bus["destination"]
        )

    return "Bus not found"

@app.route("/nearest_stop", methods=["POST"])
def nearest_stop():

    data = request.json
    user_lat = float(data["lat"])
    user_lon = float(data["lon"])

    con = sqlite3.connect("track.db")
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    buses = cur.execute("SELECT * FROM buses").fetchall()

    nearest_stop = None
    nearest_bus = None
    min_distance = 999999

    for bus in buses:

        stops = json.loads(bus["stops"])

        for s in stops:

            stop_lat = float(s["lat"])
            stop_lon = float(s["lon"])

            # Haversine distance
            R = 6371

            dlat = math.radians(stop_lat - user_lat)
            dlon = math.radians(stop_lon - user_lon)

            a = math.sin(dlat/2)**2 + math.cos(math.radians(user_lat)) * math.cos(math.radians(stop_lat)) * math.sin(dlon/2)**2
            c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

            distance = R * c

            if distance < min_distance:
                min_distance = distance
                nearest_stop = s["name"]
                nearest_bus = bus["bus_no"]

    con.close()

    if nearest_stop:

        return jsonify({
            "bus_no": nearest_bus,
            "stop": nearest_stop,
            "distance_km": round(min_distance, 2)
        })

    else:
        return jsonify({
            "error": "No stops found"
        })
# =========================

if __name__ == "__main__":
     app.run(host="0.0.0.0", port=5000, debug=True)