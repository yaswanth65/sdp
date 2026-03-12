import importlib
import threading
from pathlib import Path

import requests

from src.utils.fallback_predictor import get_available_relations
from src.utils.data_loader import ensure_model_file


_runtime_module = None
_runtime_error = None
_runtime_loading = False
_runtime_lock = threading.Lock()
_biokg_total_bytes = None

BIOKG_ARCHIVE_PATH = Path("dataset/biokg/biokg.zip")
BIOKG_ARCHIVE_URL = "http://snap.stanford.edu/ogb/data/linkproppred/biokg.zip"


def _load_runtime_module():
    ensure_model_file()
    return importlib.import_module("src.utils.model")


def _background_load_runtime():
    global _runtime_module, _runtime_error, _runtime_loading

    try:
        _runtime_module = _load_runtime_module()
        _runtime_error = None
    except Exception as exc:
        _runtime_error = exc
    finally:
        _runtime_loading = False


def start_background_runtime_load():
    global _runtime_loading

    with _runtime_lock:
        if _runtime_module is not None or _runtime_loading:
            return

        _runtime_loading = True
        threading.Thread(target=_background_load_runtime, daemon=True).start()


def require_runtime_ready():
    if _runtime_module is not None:
        return _runtime_module

    start_background_runtime_load()

    if _runtime_error is not None:
        raise RuntimeError(f"Model initialization failed: {_runtime_error}")

    raise RuntimeError(
        "Model is still initializing. The first startup downloads and prepares the BioKG dataset, which can take a long time. Please try again shortly."
    )


def get_relation_types():
    fallback_relations = get_available_relations()
    if fallback_relations:
        return fallback_relations

    if _runtime_module is not None:
        return sorted({relation[1] for relation in _runtime_module.rel_type_to_id})

    return []


def _format_megabytes(byte_count):
    return round(byte_count / (1024 * 1024), 1)


def _get_biokg_total_bytes():
    global _biokg_total_bytes

    if _biokg_total_bytes is not None:
        return _biokg_total_bytes

    try:
        response = requests.head(BIOKG_ARCHIVE_URL, allow_redirects=True, timeout=5)
        response.raise_for_status()
        content_length = response.headers.get("Content-Length")
        if content_length:
            _biokg_total_bytes = int(content_length)
    except Exception:
        _biokg_total_bytes = None

    return _biokg_total_bytes


def get_download_progress():
    downloaded_bytes = BIOKG_ARCHIVE_PATH.stat().st_size if BIOKG_ARCHIVE_PATH.exists() else 0
    total_bytes = _get_biokg_total_bytes()

    if _runtime_module is not None:
        return {
            "stage": "ready",
            "downloaded_bytes": downloaded_bytes,
            "total_bytes": total_bytes,
            "downloaded_mb": _format_megabytes(downloaded_bytes),
            "total_mb": _format_megabytes(total_bytes) if total_bytes else None,
            "percent": 100.0,
        }

    percent = None
    if total_bytes:
        percent = round(min(100.0, (downloaded_bytes / total_bytes) * 100), 1)

    if _runtime_loading and total_bytes and downloaded_bytes >= total_bytes:
        stage = "extracting_or_initializing"
    elif _runtime_loading:
        stage = "downloading_dataset"
    elif _runtime_error is not None:
        stage = "failed"
    else:
        stage = "idle"

    return {
        "stage": stage,
        "downloaded_bytes": downloaded_bytes,
        "total_bytes": total_bytes,
        "downloaded_mb": _format_megabytes(downloaded_bytes),
        "total_mb": _format_megabytes(total_bytes) if total_bytes else None,
        "percent": percent,
    }


def get_runtime_status():
    if _runtime_module is not None:
        return {
            "ready": True,
            "loading": False,
            "error": None,
            "download_progress": get_download_progress(),
        }

    return {
        "ready": False,
        "loading": _runtime_loading,
        "error": str(_runtime_error) if _runtime_error is not None else None,
        "download_progress": get_download_progress(),
    }