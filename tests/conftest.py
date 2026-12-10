import os
import subprocess
import sys
import time

import pytest

os.environ.setdefault("ACCESS_CODE_HASH", "none")  # the deployed code's hash file is not a test gate
os.environ["VIDKEEP_NO_AUTOAPP"] = "1"
os.environ["DISABLED_PLATFORMS"] = ""  # tests use YouTube-style demo links; production default switches YouTube off
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.config import Settings  # noqa: E402
from app.fake import FakeExtractor  # noqa: E402
from app.main import create_app  # noqa: E402

SAMPLES = os.environ.get("VIDKEEP_SAMPLES", "/tmp/vk-samples")


@pytest.fixture(scope="session")
def samples():
    if not os.path.exists(os.path.join(SAMPLES, "catalog.json")):
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_samples.py"), SAMPLES], check=True)
    return SAMPLES


@pytest.fixture()
def settings(tmp_path):
    return Settings(data_dir=str(tmp_path / "data"), max_workers=2, retention_min=60, analyze_per_min=1000,
                    jobs_per_min=1000, active_jobs_per_ip=10, platform_status_file=str(tmp_path / "status.json"))


@pytest.fixture()
def make_client(samples, tmp_path):
    from starlette.testclient import TestClient
    clients = []

    def _make(settings=None, delay=0.0):
        s = settings or Settings(data_dir=str(tmp_path / "data"), max_workers=2, analyze_per_min=1000, jobs_per_min=1000,
                                 active_jobs_per_ip=10, platform_status_file=str(tmp_path / "status.json"))
        ext = FakeExtractor(os.path.join(samples, "catalog.json"), chunk_delay=delay)
        app = create_app(s, ext)
        c = TestClient(app)
        c.__enter__()
        clients.append(c)
        return c
    yield _make
    for c in clients:
        c.__exit__(None, None, None)


def wait_job(client, jid, token, timeout=60, until=("ready", "error", "cancelled", "expired")):
    end = time.time() + timeout
    while time.time() < end:
        r = client.get(f"/api/jobs/{jid}", params={"token": token})
        assert r.status_code == 200, r.text
        v = r.json()
        if v["state"] in until:
            return v
        time.sleep(0.1)
    raise AssertionError("job did not finish")
