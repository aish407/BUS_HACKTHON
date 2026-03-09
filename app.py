from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

# Bus initial location
bus = {
    "bus_no": "21A",
    "lat": 13.0827,
    "lon": 80.2707
}

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/driver")
def driver():
    return render_template("driver.html")

@app.route("/bus")
def get_bus():
    return jsonify(bus)

@app.route("/update_location", methods=["POST"])
def update_location():
    data = request.json

    bus["lat"] = float(data["lat"])
    bus["lon"] = float(data["lon"])

    print("Updated location:", bus)  # debugging

    return jsonify({"status": "ok"})    

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)