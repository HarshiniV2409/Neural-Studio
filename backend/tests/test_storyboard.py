from storyboard import build_storyboard

def test_storyboard_has_five_scenes_and_duration_sums():
    board = build_storyboard("A farmer discovers a strange seed", "3d_story", 47)
    assert len(board["scenes"]) == 5
    assert sum(scene["seconds"] for scene in board["scenes"]) == 47

def test_character_guide_is_repeated_in_scene_prompts():
    board = build_storyboard("A funny stickman", "stickman_comedy", 20)
    assert all("same simple black stick figure" in scene["prompt"] for scene in board["scenes"])
    assert all(scene["narration"] == "" for scene in board["scenes"])

def test_history_storyboard_warns_about_fact_checking():
    board = build_storyboard("The Emu War", "stickman_history", 60)
    assert "verified facts" in board["notice"]
    assert len(board["scenes"]) == 5
