import json

import pytest
from fastapi import HTTPException

import app as api


def test_job_ids_accept_only_uuid_hex_ids():
    assert api.is_valid_job_id("a" * 32)
    assert not api.is_valid_job_id("a" * 12)
    assert not api.is_valid_job_id("../outputs")
    assert not api.is_valid_job_id("G" * 32)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(1.0, 8), (3.0, 24), (5.0, 40), (6.0, 48), (20.0, 48)],
)
def test_model_frame_count_respects_temporal_compression_and_model_limit(seconds, expected):
    frames = api.model_frame_count(seconds)
    assert frames == expected
    assert 8 <= frames <= 48
    assert frames % 4 == 0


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


def test_preview_mode_cannot_start_video_generation(monkeypatch):
    monkeypatch.setattr(api, "PREVIEW_ONLY", True)
    with pytest.raises(HTTPException) as error:
        api.require_generation_ready()
    assert error.value.status_code == 403


def test_model_native_dimensions_are_accepted():
    api.validate_dimensions(720, 480)


def test_non_native_dimensions_are_rejected():
    with pytest.raises(HTTPException) as error:
        api.validate_dimensions(480, 720)
    assert error.value.status_code == 422
