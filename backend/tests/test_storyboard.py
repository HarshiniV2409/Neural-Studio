from storyboard import build_storyboard


def test_storyboard_has_five_scenes_and_exact_duration():
    board = build_storyboard("A farmer discovers a strange seed", "3d_story", 47)
    assert len(board["scenes"]) == 5
    assert sum(scene["seconds"] for scene in board["scenes"]) == 47
    assert board["duration_seconds"] == 47


def test_character_guide_is_repeated_in_scene_prompts():
    board = build_storyboard("A funny stickman", "stickman_comedy", 20)
    assert all("same simple black stick figure" in scene["prompt"] for scene in board["scenes"])
    assert all(scene["narration"] == "" for scene in board["scenes"])
    assert board["voiceover_script"] == ""


def test_storyboard_contains_a_real_first_draft_voiceover():
    board = build_storyboard("A farmer discovers a strange seed", "3d_story", 45)
    assert len(board["voiceover_script"]) > 100
    assert "No one expected" in board["scenes"][0]["narration"]
    assert "not what anyone expected" in board["scenes"][-1]["narration"]
    assert all(scene["visual_direction"] for scene in board["scenes"])
    assert board["is_template"] is True


def test_history_storyboard_requires_fact_checking():
    board = build_storyboard("The Emu War", "stickman_history", 60)
    assert "Verify years" in board["notice"]
    assert "documented outcome" in board["voiceover_script"]
    assert len(board["scenes"]) == 5


def test_invalid_style_and_duration_are_rejected():
    import pytest

    with pytest.raises(ValueError):
        build_storyboard("A test topic", "unknown_style", 45)
    with pytest.raises(ValueError):
        build_storyboard("A test topic", "3d_story", 5)
