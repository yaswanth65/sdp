from flask import request, render_template, send_file
import pandas as pd
import torch
import io
from src.utils.drug_search import get_drug_name_by_id, resolve_drug_identifier
from src.utils.fallback_predictor import predict_from_edge_lookup
from src.utils.runtime_state import require_runtime_ready

def register_batch(app):
    @app.route("/batch", methods=["GET", "POST"])
    def batch():
        if request.method == "POST":
            runtime = None
            try:
                runtime = require_runtime_ready()
            except Exception:
                runtime = None

            if runtime is not None:
                model = runtime.model
                graph = runtime.graph
                flat_edge_index = runtime.flat_edge_index
                flat_edge_type = runtime.flat_edge_type
                rel_type_to_id = runtime.rel_type_to_id

            file = request.files.get("file") or request.files.get("csv_file")
            if not file or not file.filename.endswith(".csv"):
                return render_template("batch.html", error="Please upload a valid CSV file.")

            df = pd.read_csv(file)
            results = []

            for _, row in df.iterrows():
                try:
                    d1 = resolve_drug_identifier(row.get("drug1_id"), row.get("drug1_name"))
                    d2 = resolve_drug_identifier(row.get("drug2_id"), row.get("drug2_name"))
                    rel = row["relation_type"]

                    if runtime is None:
                        fallback = predict_from_edge_lookup(d1, d2, rel)
                        score = fallback["score"]
                        source = fallback["source"]
                    else:
                        matched_rel = next((k for k in rel_type_to_id if k[1] == rel), None)

                        if matched_rel is None:
                            score = "Invalid relation"
                            source = "invalid-relation"
                        else:
                            src_type, _, dst_type = matched_rel
                            out = model(graph.x_dict, flat_edge_index, flat_edge_type)
                            emb1 = out[:graph[src_type].num_nodes][d1]
                            emb2 = out[:graph[dst_type].num_nodes][d2]
                            score = torch.sigmoid((emb1 * emb2).sum()).item()
                            source = "kgnn-model"

                    results.append({
                        "drug1_id": d1,
                        "drug2_id": d2,
                        "drug1_name": row.get("drug1_name") or get_drug_name_by_id(d1) or "",
                        "drug2_name": row.get("drug2_name") or get_drug_name_by_id(d2) or "",
                        "relation_type": rel,
                        "predicted_score": score,
                        "prediction_source": source
                    })
                except Exception as e:
                    results.append({
                        "drug1_id": row.get("drug1_id", ""),
                        "drug2_id": row.get("drug2_id", ""),
                        "drug1_name": row.get("drug1_name", ""),
                        "drug2_name": row.get("drug2_name", ""),
                        "relation_type": row.get("relation_type", ""),
                        "predicted_score": str(e),
                        "prediction_source": "error"
                    })

            df_out = pd.DataFrame(results)
            buffer = io.StringIO()
            df_out.to_csv(buffer, index=False)
            buffer.seek(0)

            return send_file(
                io.BytesIO(buffer.read().encode()),
                mimetype='text/csv',
                download_name='predictions.csv',
                as_attachment=True
            )

        return render_template("batch.html")
