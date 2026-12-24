import json

import pytest

import app as api


def test_job_ids_accept_current_and_legacy_ids():
    assert api.is_valid_job_id("a" * 32)
    assert api.is_valid_job_id("a" * 12)
    assert not api.is_valid_job_id("../outputs")
    assert not api.is_valid_job_id("G" * 32)


@pytest.mark.parametrize(
    ("seconds", "fps", "expected"),
    [(9, 24, 216), (5.5, 24, 132), (1, 12, 12), (120, 60, 1800)],
)
def test_scene_duration_is_converted_to_frame_count(seconds, fps, expected):
    assert api.calculate_scene_frames(seconds, fps) == expected


def test_save_job_writes_valid_atomic_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "OUT", tmp_path)
    job = {"job_id": "b" * 32, "status": "queued", "progress": 0}
    api.save_job(job)
    saved = tmp_path / job["job_id"] / "job.json"
    assert json.loads(saved.read_text(encoding="utf-8")) == job
    assert not (saved.parent / "job.json.tmp").exists()


def test_restore_jobs_marks_running_work_as_interrupted(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "OUT", tmp_path)
    api.JOBS.clear()
    job_id = "c" * 32
    folder = tmp_path / job_id
    folder.mkdir()
    (folder / "job.json").write_text(
        json.dumps({"job_id": job_id, "status": "running", "progress": 22}),
        encoding="utf-8",
    )

    api.restore_jobs()

    restored = api.JOBS[job_id]
    assert restored["status"] == "interrupted"
    assert "restarted" in restored["error"]


def test_restore_jobs_keeps_completed_work(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "OUT", tmp_path)
    api.JOBS.clear()
    job_id = "d" * 32
    folder = tmp_path / job_id
    folder.mkdir()
    expected = {"job_id": job_id, "status": "completed", "progress": 100}
    (folder / "job.json").write_text(json.dumps(expected), encoding="utf-8")

    api.restore_jobs()

    assert api.JOBS[job_id] == expected


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self.payload = payload or {}

    def json(self):
        return self.payload


class FakeAsyncClient:
    responses = {}

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    async def get(self, url):
        endpoint = url.rsplit("/", 1)[-1]
        return self.responses[endpoint]


def test_engine_status_distinguishes_reachable_but_protected_api(tmp_path, monkeypatch):
    import asyncio

    monkeypatch.setattr(api, "PREVIEW_ONLY", False)
    monkeypatch.setattr(api, "WORKFLOW_PATH", tmp_path / "missing-workflow.json")
    FakeAsyncClient.responses = {
        "system_stats": FakeResponse(403),
        "queue": FakeResponse(403),
    }
    monkeypatch.setattr(api.httpx, "AsyncClient", FakeAsyncClient)

    result = asyncio.run(api.engine_status_payload())

    assert result["online"] is True
    assert result["server_reachable"] is True
    assert result["api_accessible"] is False
    assert result["ready_for_submission"] is False
    assert "protected" in result["message"].lower()


def test_engine_status_falls_back_to_queue_when_stats_is_protected(tmp_path, monkeypatch):
    import asyncio

    monkeypatch.setattr(api, "PREVIEW_ONLY", False)
    monkeypatch.setattr(api, "WORKFLOW_PATH", tmp_path / "missing-workflow.json")
    FakeAsyncClient.responses = {
        "system_stats": FakeResponse(403),
        "queue": FakeResponse(200, {"queue_running": [], "queue_pending": []}),
    }
    monkeypatch.setattr(api.httpx, "AsyncClient", FakeAsyncClient)

    result = asyncio.run(api.engine_status_payload())

    assert result["online"] is True
    assert result["api_accessible"] is True
    assert result["reachable_endpoints"] == ["/queue"]


class FakeSocket:
    def __init__(self, messages):
        self.messages = iter(messages)
        self.closed = False
        self.timeout = None

    def settimeout(self, value):
        self.timeout = value

    def recv(self):
        return next(self.messages)

    def close(self):
        self.closed = True


def test_comfy_websocket_url_uses_expected_local_route(monkeypatch):
    monkeypatch.setattr(api, "COMFY", "http://127.0.0.1:8188")
    assert api.comfy_websocket_url().startswith("ws://127.0.0.1:8188/ws?clientId=")


def test_websocket_progress_is_filtered_by_prompt_id():
    import json

    socket = FakeSocket([
        json.dumps({"type": "progress", "data": {"prompt_id": "other", "value": 1, "max": 2}}),
        json.dumps({"type": "progress", "data": {"prompt_id": "target", "value": 3, "max": 4, "node": "9"}}),
        json.dumps({"type": "executing", "data": {"prompt_id": "target", "node": None}}),
    ])
    updates = []

    completed = api.wait_for_comfy_execution(
        socket,
        "target",
        lambda value, node: updates.append((value, node)),
    )

    assert completed is True
    assert updates == [(75, "9")]
    assert socket.closed is True


def test_websocket_execution_error_is_reported():
    import json

    socket = FakeSocket([
        json.dumps({
            "type": "execution_error",
            "data": {
                "prompt_id": "target",
                "exception_message": "Missing video model weights",
            },
        })
    ])

    with pytest.raises(RuntimeError, match="Missing video model weights"):
        api.wait_for_comfy_execution(socket, "target", lambda value, node: None)
    assert socket.closed is True
