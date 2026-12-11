from flask import Flask, jsonify
from flask_cors import CORS

from monitoring.temperature_monitor import get_cpu_temperature
from monitoring.gpu_monitor import get_gpu_info
from monitoring.system_monitor import get_system_info
from monitoring.drive_monitor import (
    detect_drives,
    inspect_drive,
    DriveMonitorError
)

from monitoring.health_monitor import (
    assess_cpu_health,
    assess_memory_health,
    assess_gpu_health
)

from monitoring.network_monitor import get_network_info

app = Flask(__name__)

# Allow requests from our local React development server
CORS(
    app,
    resources={
        r"/api/*": {
            "origins": "http://localhost:5173"
        }
    }
)


@app.route("/api/drives", methods=["GET"])
def drives():
    try:
        return jsonify(detect_drives())

    except DriveMonitorError as error:
        return jsonify({"error": str(error)}), 500


@app.route("/api/drives/<int:index>", methods=["GET"])
def drive_details(index):
    try:
        available = detect_drives()

        if index >= len(available):
            return jsonify({"error": "Drive not found."}), 404

        result = inspect_drive(available[index])

        return jsonify(result)

    except DriveMonitorError as error:
        return jsonify({"error": str(error)}), 500

@app.route("/api/system", methods=["GET"])
def system():
    try:
        return jsonify(get_system_info())
    except Exception as error:
        return jsonify({"error": str(error)}), 500

@app.route('/api/temperature')
def temperature():
    return get_cpu_temperature()

@app.route("/api/gpu", methods=["GET"])
def gpu():
    return jsonify(get_gpu_info())

@app.route("/api/health", methods=["GET"])
def health():
    system = get_system_info()
    temperature_data = get_cpu_temperature()
    gpu = get_gpu_info()

    cpu_temperature = None

    if temperature_data.get("available"):
        temperatures = temperature_data.get("temperatures", [])

        if temperatures:
            cpu_temperature = max(temperatures)

    return jsonify({
        "cpu": assess_cpu_health(
            system["cpu"],
            cpu_temperature
        ),
        "memory": assess_memory_health(
            system["memory"]
        ),
        "gpu": assess_gpu_health(gpu)
    })

@app.route("/api/network", methods=["GET"])
def network():
    try:
        return jsonify(get_network_info())
    except Exception as error:
        return jsonify({"error": str(error)}), 500

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )

