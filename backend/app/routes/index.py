from flask import render_template, jsonify, request, session, send_file
import os

from src.utils.drug_search import has_search_index, search_drugs
from src.utils.runtime_state import get_relation_types as load_relation_types, get_runtime_status

def register_index(app):
    @app.route("/", methods=["GET"])
    def index():
        result = session.pop("prediction_result", None)
        error = request.args.get("error")
        return render_template("index.html", prediction_result=result, error=error)

    @app.route("/relations", methods=["GET"])
    def get_relation_types():
        return jsonify(load_relation_types())

    @app.route("/status", methods=["GET"])
    def runtime_status():
        return jsonify(get_runtime_status())

    @app.route("/drug_search", methods=["GET"])
    def drug_search():
        query = request.args.get("q", "")
        limit = min(int(request.args.get("limit", 10)), 20)
        return jsonify({
            "ready": has_search_index(),
            "results": search_drugs(query, limit=limit),
        })

    @app.route("/download_log", methods=["GET"])
    def download_log():
        log_path = "predictions_log.csv"
        if os.path.exists(log_path):
            return send_file(log_path, as_attachment=True)
        return "No prediction log found.", 404

    return app
