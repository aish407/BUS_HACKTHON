from flask import Flask, jsonify, render_template

app = Flask(__name__)

# Dummy bus data (simulate GPS buses)
buses = [
    {
        "bus_no": "21A",
        "lat": 13.0827,
        "lon": 80.2707,
        "distance": "500m",
        "seats": 6,
        "crowd": "Low"
    },
    {
        "bus_no": "47B",
        "lat": 13.0877,
        "lon": 80.2785,
        "distance": "1.2km",
        "seats": 2,
        "crowd": "High"
    },
    {
        "bus_no": "102",
        "lat": 13.0790,
        "lon": 80.2600,
        "distance": "800m",
        "seats": 12,
        "crowd": "Medium"
    }
]

@app.route('/')
def home():
    return render_template("index.html")
@app.route("/driver")
def driver_page():
    return render_template("driver.html")

@app.route('/buses')
def get_buses():
    return jsonify(buses)


if __name__ == '__main__':
    app.run(host="0.0.0.0", port=5000, debug=True)