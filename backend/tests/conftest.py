import os
import sys
import tempfile
from pathlib import Path

# Point the app at a throwaway database before anything from it is imported.
_tmp = Path(tempfile.mkdtemp(prefix="docintel-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp / 'test.db'}"
os.environ["UPLOAD_DIR"] = str(_tmp / "uploads")
os.environ["EMBEDDING_BACKEND"] = "hash"
os.environ["LLM_PROVIDER"] = "none"
os.environ["API_KEY"] = ""

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pytest  # noqa: E402

from app import jobs  # noqa: E402
from app.db import Base, engine, init_db  # noqa: E402
from app.pipeline.process import process_document  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    init_db()
    yield


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    # Run jobs right away instead of in the background, so tests can check the result.
    monkeypatch.setattr(jobs, "enqueue", process_document)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def tmp_dir(tmp_path):
    return tmp_path
