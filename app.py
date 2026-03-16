from flask import Flask, jsonify, render_template, request
import sqlite3
import json
from datetime import datetime
import math
import ollama
import google.generativeai as genai
from ultralytics import YOLO
import cv2
import numpy as np


genai.configure(api_key="AIzaSyDqYs_gODF9HmtGE-0_nGaKn-Tg7T4-FBM")
gemini_model = genai.GenerativeModel("gemini-2.5-flash-lite")

app = Flask(__name__)

# =========================
# DATABASE INITIALIZATION
# =========================
bus_crowd_data = {}  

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
    bus_no = data.get("bus_no")
    start = data.get("start")
    destination = data.get("destination")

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

        # Search by bus number
        if bus_no and bus_no.lower() in bus["bus_no"].lower():
            matched.append({
                "bus_no": bus["bus_no"],
                "type": bus["type"]
            })
            continue

        # Search by destination
        if destination and destination in route:
            matched.append({
                "bus_no": bus["bus_no"],
                "type": bus["type"]
            })
            continue

        # Search by start and destination
        if start and destination:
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
@app.route("/route_suggestions", methods=["POST"])
def route_suggestions():

    data = request.json

    user_lat = float(data["lat"])
    user_lon = float(data["lon"])
    destination = data["destination"]

    con = sqlite3.connect("track.db")
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    buses = cur.execute("SELECT * FROM buses").fetchall()

    fastest = None
    cheapest = None

    min_time = 999999
    min_cost = 999999

    for bus in buses:

        stops = json.loads(bus["stops"])

        for s in stops:

            stop_lat = float(s["lat"])
            stop_lon = float(s["lon"])

            # distance calculation
            R = 6371

            dlat = math.radians(stop_lat - user_lat)
            dlon = math.radians(stop_lon - user_lon)

            a = math.sin(dlat/2)**2 + math.cos(math.radians(user_lat)) * math.cos(math.radians(stop_lat)) * math.sin(dlon/2)**2
            c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

            distance = R * c

            # assume bus speed 30km/h
            time_minutes = (distance / 30) * 60

            # assume ₹5 per km
            cost = distance * 5

            if time_minutes < min_time:
                min_time = time_minutes
                fastest = {
                    "bus": bus["bus_no"],
                    "time": round(time_minutes)
                }

            if cost < min_cost:
                min_cost = cost
                cheapest = {
                    "bus": bus["bus_no"],
                    "cost": round(cost)
                }

    con.close()

    return jsonify({
        "fastest": fastest,
        "cheapest": cheapest
    })
@app.route("/plan_trip", methods=["POST"])
def plan_trip():

    data = request.json

    start = data["start"].strip().lower()
    destination = data["destination"].strip().lower()

    con = sqlite3.connect("track.db")
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    buses = cur.execute("SELECT * FROM buses").fetchall()

    direct_routes = []
    transfer_routes = []

    # Convert buses to route lists
    routes = []

    for bus in buses:

        stops = json.loads(bus["stops"])

        route = [bus["start_location"].lower()]

        for s in stops:
            route.append(s["name"].lower())

        route.append(bus["destination"].lower())

        routes.append({
            "bus": bus["bus_no"],
            "route": route
        })

    # DIRECT BUS
    for r in routes:

        if start in r["route"] and destination in r["route"]:

            if r["route"].index(start) < r["route"].index(destination):

                direct_routes.append({
                    "bus": r["bus"]
                })

    # TRANSFER BUS
    for r1 in routes:

        if start in r1["route"]:

            for transfer in r1["route"]:

                for r2 in routes:

                    if transfer in r2["route"] and destination in r2["route"]:

                        if r2["route"].index(transfer) < r2["route"].index(destination):

                            transfer_routes.append({
                                "bus1": r1["bus"],
                                "bus2": r2["bus"],
                                "transfer": transfer
                            })

    con.close()

    return jsonify({
        "direct": direct_routes,
        "transfer": transfer_routes
    })
# @app.route("/ai_chat", methods=["POST"])
# def ai_chat():

#     data=request.json
#     message=data["message"]

#     con=sqlite3.connect("track.db")
#     con.row_factory=sqlite3.Row
#     cur=con.cursor()

#     buses=cur.execute("SELECT * FROM buses").fetchall()

#     routes=[]

#     for bus in buses:

#         stops=json.loads(bus["stops"])

#         route=[bus["start_location"]]

#         for s in stops:
#             route.append(s["name"])

#         route.append(bus["destination"])

#         routes.append({
#             "bus":bus["bus_no"],
#             "route":route
#         })

#     prompt=f"""
# You are a bus travel assistant.

# Bus routes:
# {routes}

# User question:
# {message}

# Explain how the user can travel using buses.
# If no direct bus exists suggest nearest stop and transfer.
# """

#     response=ollama.chat(
#         model="phi3",
#         messages=[{"role":"user","content":prompt}]
#     )

#     return jsonify({
#         "reply":response["message"]["content"]
#     })
# @app.route("/ai_page")
# def ai_page():

#     message = request.args.get("message")

#     con = sqlite3.connect("track.db")
#     con.row_factory = sqlite3.Row
#     cur = con.cursor()

#     buses = cur.execute("SELECT * FROM buses").fetchall()

#     routes = []

#     for bus in buses:

#         stops = json.loads(bus["stops"])

#         route = [bus["start_location"]]

#         for s in stops:
#             route.append(s["name"])

#         route.append(bus["destination"])

#         routes.append({
#             "bus": bus["bus_no"],
#             "route": route
#         })

#     prompt=f"""
# You are a smart bus assistant.

# Bus routes:
# {routes}

# User question:
# {message}

# Explain clearly how the user can travel.
# If no direct bus exists suggest transfer buses.
# """

#     response = ollama.chat(
#         model="phi3",
#         messages=[{"role":"user","content":prompt}]
#     )

#     answer = response["message"]["content"]

#     return render_template(
#         "ai.html",
#         question=message,
#         answer=answer

#     )


# @app.route("/askAi", methods=["POST"])
# def askAi():

#     data = request.json
#     message = data["message"]

#     con = sqlite3.connect("track.db")
#     con.row_factory = sqlite3.Row
#     cur = con.cursor()

#     buses = cur.execute("SELECT * FROM buses").fetchall()

#     routes = []

#     for bus in buses:

#         stops = json.loads(bus["stops"])

#         route = [bus["start_location"]]

#         for s in stops:
#             route.append(s["name"])

#         route.append(bus["destination"])

#         routes.append({
#             "bus": bus["bus_no"],
#             "route": route
#         })

#     prompt = f"""
# You are a smart bus assistant.

# Bus routes:
# {routes}

# User question:
# {message}

# Explain clearly how the user can travel.
# If no direct bus exists suggest transfer buses.
# """

#     response = model.generate_content(prompt)

#     return jsonify({
#         "reply": response.text
#     })
@app.route("/askAi", methods=["POST"])
def askAi():

    data = request.json
    message = data.get("message","")

    con = sqlite3.connect("track.db")
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    buses = cur.execute("SELECT * FROM buses").fetchall()

    routes = []

    for bus in buses:

        stops = json.loads(bus["stops"])

        route = [bus["start_location"]]

        for s in stops:
            route.append(s["name"])

        route.append(bus["destination"])

        routes.append({
            "bus": bus["bus_no"],
            "route": route
        })

    prompt = f"""
You are a smart bus assistant.

Bus routes:
{routes}

User question:
{message}

Explain clearly how the user can travel.
If no direct bus exists suggest transfer buses.
"""

    try:

        response = gemini_model.generate_content(prompt)

        reply = response.text if response.text else "I couldn't generate a response."

    except Exception as e:
        reply = "AI error: " + str(e)

    return jsonify({
        "reply": reply
    })    
    
 
yolo_model = YOLO("yolo26n.pt")

@app.route("/update_occupancy", methods=["POST"])
def update_occupancy():

    if 'image' not in request.files:
        return jsonify({"error": "No image uploaded"}), 400

    bus_no = request.form.get("bus_no", "unknown")

    file = request.files['image']

    # Convert image to OpenCV format
    img_bytes = file.read()
    nparr = np.frombuffer(img_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    # Run YOLO inference (detect only people -> class 0)
    results = yolo_model.predict(
        source=img,
        classes=[0],      # 0 = person
        conf=0.30,
        iou=0.45,
        device="cpu",
        verbose=False
    )

    # Extract detected boxes
    boxes = results[0].boxes

    # Count number of people
    if boxes is not None:
        passenger_count = len(boxes)
    else:
        passenger_count = 0

    # Crowd status logic
    if passenger_count <= 15:
        status = "Low"
    elif passenger_count <= 30:
        status = "Medium"
    else:
        status = "High / Crowded"
    # Save YOLO result for this bus
    bus_crowd_data[bus_no] = {
        "passenger_count": passenger_count,
        "status": status
    }

    return jsonify({
        "bus_no": bus_no,
        "passenger_count": passenger_count,
        "status": status
    })
    # return jsonify({
    #     "bus_no": bus_no,
    #     "passenger_count": passenger_count,
    #     "status": status
    # })

@app.route("/bus_status/<bus_no>")
def bus_status(bus_no):
        if bus_no in bus_crowd_data:
            return jsonify(bus_crowd_data[bus_no])
        return jsonify({
    "passenger_count": 0,
    "status": "Unknown"
    })
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
