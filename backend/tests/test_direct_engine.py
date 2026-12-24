import pytest

from direct_engine import render_clip


def test_rejects_invalid_cogvideox_frame_count_before_loading_torch(tmp_path):
    with pytest.raises(ValueError, match="divisible by 4"):
        render_clip(
            prompt="A paper boat floating through a stream",
            output_path=tmp_path / "invalid.mp4",
            num_frames=49,
        )


def test_rejects_dimensions_not_aligned_to_16_before_loading_torch(tmp_path):
    with pytest.raises(ValueError, match="divisible by 16"):
        render_clip(
            prompt="A paper boat floating through a stream",
            output_path=tmp_path / "invalid.mp4",
            width=481,
            height=720,
        )
