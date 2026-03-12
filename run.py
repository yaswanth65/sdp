import os
import sys
from pathlib import Path
from flask import Flask

from src.utils.runtime_state import start_background_runtime_load

# ─── Setup Paths ───────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR / "backend"))
sys.path.insert(0, str(BASE_DIR / "src"))


def load_fallback_env_from_render_yaml():
    render_yaml_path = BASE_DIR / "render.yaml"
    if not render_yaml_path.exists():
        return

    current_key = None
    for raw_line in render_yaml_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("- key:"):
            current_key = line.split(":", 1)[1].strip()
        elif current_key and line.startswith("value:") and not os.environ.get(current_key):
            os.environ[current_key] = line.split(":", 1)[1].strip()
            current_key = None

# ─── Load environment variables (only for local dev) ───────────────────────────────
if os.environ.get("FLASK_ENV") != "production":
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=BASE_DIR / ".env", override=True)

load_fallback_env_from_render_yaml()

# ─── Create Flask App ──────────────────────────────────────────────────────────────
app = Flask(
    __name__,
    template_folder=BASE_DIR / "backend" / "app" / "templates",
    static_folder=BASE_DIR / "backend" / "app" / "static"
)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "supersecretkey")

# ─── Register Routes ───────────────────────────────────────────────────────────────
try:
    from backend.app.routes import init_routes
    init_routes(app)
except Exception as e:
    app.logger.error(f"Failed to register routes: {e}")
    raise

start_background_runtime_load()

# ─── Entry Point ───────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False)
