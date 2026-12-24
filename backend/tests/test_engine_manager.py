from engine_manager import compatibility_report


def hardware(ram=32, vram=16, free_disk=100, backend="CUDA", runtime=True, available=None):
    return {
        "os": "test",
        "python": "3.11",
        "ram_gb": ram,
        "ram_available_gb": ram - 4,
        "free_disk_gb": free_disk,
        "display_adapters": ["Test GPU"],
        "accelerator": {
            "available": (backend in {"CUDA", "ROCm"}) if available is None else available,
            "runtime_installed": runtime,
            "backend": backend,
            "name": "Test GPU",
            "vram_gb": vram,
            "reason": None,
        },
    }


def test_compatible_cuda_machine_passes_conservative_requirements(monkeypatch):
    monkeypatch.setattr("engine_manager.detect_hardware", lambda: hardware())
    result = compatibility_report()
    assert result["compatible"] is True
    assert result["runtime_ready"] is True
    assert result["installation_allowed"] is True


def test_four_gb_gpu_and_eight_gb_ram_are_blocked(monkeypatch):
    monkeypatch.setattr(
        "engine_manager.detect_hardware",
        lambda: hardware(ram=8, vram=4, free_disk=100),
    )
    result = compatibility_report()
    assert result["compatible"] is False
    assert any("VRAM" in reason for reason in result["reasons"])
    assert any("system RAM" in reason for reason in result["reasons"])


def test_windows_directml_backend_is_not_accepted(monkeypatch):
    monkeypatch.setattr(
        "engine_manager.detect_hardware",
        lambda: hardware(backend="DirectML", runtime=True, available=True),
    )
    result = compatibility_report()
    assert result["compatible"] is False
    assert any("DirectML" in reason for reason in result["reasons"])


def test_low_disk_space_blocks_model_download(monkeypatch):
    monkeypatch.setattr(
        "engine_manager.detect_hardware",
        lambda: hardware(free_disk=10),
    )
    result = compatibility_report()
    assert result["compatible"] is False
    assert any("free disk" in reason for reason in result["reasons"])


def test_twelve_gb_gpu_is_blocked_for_unquantized_fp16_runtime(monkeypatch):
    monkeypatch.setattr(
        "engine_manager.detect_hardware",
        lambda: hardware(ram=32, vram=12, free_disk=100),
    )
    result = compatibility_report()
    assert result["compatible"] is False
    assert any("16.0 GB GPU VRAM" in reason for reason in result["reasons"])


def test_sixteen_gb_gpu_meets_the_vram_gate(monkeypatch):
    monkeypatch.setattr(
        "engine_manager.detect_hardware",
        lambda: hardware(ram=32, vram=16, free_disk=100),
    )
    result = compatibility_report()
    assert result["compatible"] is True
