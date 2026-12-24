import pytest

from workflow_adapter import (
    apply_bindings,
    find_video_reference,
    validate_workflow,
)


@pytest.fixture
def graph():
    return {
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old", "clip": ["1", 0]}},
        "9": {"class_type": "KSampler", "inputs": {"seed": 123}},
    }


def test_validate_accepts_prompt_binding(graph):
    validate_workflow(graph, {"prompt": {"node_id": "6", "input_name": "text"}})


def test_validate_rejects_missing_node(graph):
    with pytest.raises(ValueError):
        validate_workflow(graph, {"prompt": {"node_id": "99", "input_name": "text"}})


def test_validate_rejects_regular_canvas_workflow():
    with pytest.raises(ValueError, match="API-format"):
        validate_workflow({"nodes": [], "links": []}, {"prompt": {"node_id": "1", "input_name": "text"}})


def test_apply_binding_copies_graph(graph):
    changed = apply_bindings(
        graph,
        {
            "prompt": {"node_id": "6", "input_name": "text"},
            "seed": {"node_id": "9", "input_name": "seed"},
        },
        {"prompt": "fox in snow", "seed": 777},
    )
    assert changed["6"]["inputs"]["text"] == "fox in snow"
    assert changed["9"]["inputs"]["seed"] == 777
    assert graph["6"]["inputs"]["text"] == "old"


def test_find_direct_video_reference():
    item = {"outputs": {"20": {"videos": [
        {"filename": "scene.mp4", "subfolder": "jobs", "type": "output"}
    ]}}}
    assert find_video_reference(item) == {
        "filename": "scene.mp4", "subfolder": "jobs", "type": "output"
    }


def test_find_video_inside_comfy_ui_preview():
    item = {"outputs": {"20": {"ui": {"videos": [
        {"filename": "scene.mp4", "subfolder": "", "type": "output"}
    ]}}}}
    assert find_video_reference(item)["filename"] == "scene.mp4"


def test_images_are_not_video():
    assert find_video_reference({"outputs": {"2": {"images": [{"filename": "frame.png"}]}}}) is None


def test_infer_workflow_bindings_from_node_titles_and_inputs():
    from workflow_adapter import infer_workflow_bindings

    graph = {
        "6": {
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "CLIP Text Encode (Positive Prompt)"},
            "inputs": {"text": "describe the scene"},
        },
        "7": {
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "CLIP Text Encode (Negative Prompt)"},
            "inputs": {"text": "bad quality"},
        },
        "9": {
            "class_type": "KSampler",
            "inputs": {"seed": 12345, "steps": 20},
        },
        "10": {
            "class_type": "EmptyLTXVLatentVideo",
            "inputs": {"width": 512, "height": 768, "length": 97},
        },
    }

    result = infer_workflow_bindings(graph)

    assert result["suggested_bindings"] == {
        "prompt": {"node_id": "6", "input_name": "text"},
        "negative_prompt": {"node_id": "7", "input_name": "text"},
        "seed": {"node_id": "9", "input_name": "seed"},
        "width": {"node_id": "10", "input_name": "width"},
        "height": {"node_id": "10", "input_name": "height"},
        "frames": {"node_id": "10", "input_name": "length"},
    }
    assert result["ambiguous_fields"] == []


def test_infer_workflow_does_not_guess_between_two_prompt_nodes():
    from workflow_adapter import infer_workflow_bindings

    graph = {
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "first"}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "second"}},
    }

    result = infer_workflow_bindings(graph)

    assert "prompt" not in result["suggested_bindings"]
    assert "prompt" in result["ambiguous_fields"]
