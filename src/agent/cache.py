import hashlib
import json
from pathlib import Path

from src.agent.checklist import CHECKLIST

RAW_DIR = Path("data/raw")
CACHE_DIR = Path("data/cache")
ERROR_VERDICT = "Erreur d'analyse"


def cache_path(source: str) -> Path:
    digest = hashlib.sha1()
    digest.update((RAW_DIR / source).read_bytes())
    digest.update(json.dumps(CHECKLIST, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    return CACHE_DIR / f"{Path(source).stem}_{digest.hexdigest()[:16]}.json"


def load_cached(source: str) -> list[dict] | None:
    try:
        path = cache_path(source)
    except FileNotFoundError:
        return None
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def save_cached(source: str, results: list[dict]) -> Path | None:
    if any(result.get("verdict") == ERROR_VERDICT for result in results):
        return None
    try:
        path = cache_path(source)
    except FileNotFoundError:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return path