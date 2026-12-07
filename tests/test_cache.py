import src.agent.cache as cache


def setup(tmp_path, monkeypatch, content="politique v1"):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "doc.txt").write_text(content, encoding="utf-8")
    monkeypatch.setattr(cache, "RAW_DIR", raw)
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    return raw


def test_roundtrip(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    results = [{"id": 1, "verdict": "Conforme"}]
    assert cache.load_cached("doc.txt") is None
    assert cache.save_cached("doc.txt", results) is not None
    assert cache.load_cached("doc.txt") == results


def test_cache_is_invalidated_when_the_file_changes(tmp_path, monkeypatch):
    raw = setup(tmp_path, monkeypatch)
    cache.save_cached("doc.txt", [{"id": 1, "verdict": "Conforme"}])
    (raw / "doc.txt").write_text("politique v2", encoding="utf-8")
    assert cache.load_cached("doc.txt") is None


def test_results_with_errors_are_not_cached(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    assert cache.save_cached("doc.txt", [{"id": 1, "verdict": "Erreur d'analyse"}]) is None
    assert cache.load_cached("doc.txt") is None


def test_missing_raw_file_is_not_an_error(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    assert cache.load_cached("absent.txt") is None
    assert cache.save_cached("absent.txt", [{"id": 1, "verdict": "Conforme"}]) is None