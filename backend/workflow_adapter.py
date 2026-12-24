from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".mkv"}


def validate_workflow(workflow: dict[str, Any], bindings: dict[str, Any]) -> None:
    if not workflow:
        raise ValueError("Workflow JSON is empty.")
    if not all(isinstance(node, dict) and "class_type" in node for node in workflow.values()):
        raise ValueError("Expected a ComfyUI API-format workflow, not regular canvas JSON.")
    if not bindings.get("prompt"):
        raise ValueError("A positive prompt node/input mapping is required.")
    for name, binding in bindings.items():
        if binding is None:
            continue
        node_id = str(binding.get("node_id", ""))
        input_name = str(binding.get("input_name", ""))
        node = workflow.get(node_id)
        if not node_id or not input_name or not isinstance(node, dict):
            raise ValueError(f"Invalid node mapping for {name}.")
        if input_name not in node.get("inputs", {}):
            raise ValueError(f"Input {input_name!r} is missing on node {node_id!r}.")


def apply_bindings(
    workflow: dict[str, Any], bindings: dict[str, Any], values: dict[str, Any]
) -> dict[str, Any]:
    result = deepcopy(workflow)
    for key, binding in bindings.items():
        value = values.get(key)
        if binding is None or value is None:
            continue
        node = result[str(binding["node_id"])]
        input_name = str(binding["input_name"])
        if input_name not in node.get("inputs", {}):
            raise ValueError(f"Input {input_name!r} is missing on node {binding['node_id']!r}.")
        node["inputs"][input_name] = value
    return result


def find_video_reference(history_item: dict[str, Any]) -> dict[str, str] | None:
    """Find a saved video whether ComfyUI exposes it directly or under its UI preview."""
    def walk(value: Any):
        if isinstance(value, dict):
            filename = str(value.get("filename", ""))
            if Path(filename).suffix.lower() in VIDEO_EXTENSIONS:
                yield value
            for child in value.values():
                yield from walk(child)
        elif isinstance(value, list):
            for child in value:
                yield from walk(child)

    outputs = history_item.get("outputs") or {}
    for value in walk(outputs):
        return {
            "filename": str(value["filename"]),
            "subfolder": str(value.get("subfolder", "")),
            "type": str(value.get("type", "output")),
        }
    return None


def infer_workflow_bindings(workflow: dict[str, Any]) -> dict[str, Any]:
    """Suggest safe ComfyUI input bindings without guessing between ambiguous nodes."""
    candidates: dict[str, list[dict[str, str]]] = {
        "prompt": [],
        "negative_prompt": [],
        "seed": [],
        "width": [],
        "height": [],
        "frames": [],
    }

    def title_for(node: dict[str, Any]) -> str:
        meta = node.get("_meta") or {}
        return str(meta.get("title") or node.get("title") or "").lower()

    for node_id, node in workflow.items():
        if not isinstance(node, dict) or not isinstance(node.get("inputs"), dict):
            continue
        inputs = node["inputs"]
        node_type = str(node.get("class_type", "")).lower()
        title = title_for(node)
        binding_base = {"node_id": str(node_id)}

        text_input = next(
            (name for name in ("text", "prompt", "positive_prompt") if name in inputs),
            None,
        )
        if text_input and ("text" in node_type or "encode" in node_type or "prompt" in node_type):
            candidate = {**binding_base, "input_name": text_input}
            if "negative" in title:
                candidates["negative_prompt"].append(candidate)
            elif "positive" in title or "positive" in node_type:
                candidates["prompt"].append(candidate)
            else:
                candidates["prompt"].append(candidate)

        seed_input = next(
            (name for name in ("seed", "noise_seed") if name in inputs),
            None,
        )
        if seed_input and ("sampler" in node_type or "noise" in node_type):
            candidates["seed"].append({**binding_base, "input_name": seed_input})

        if "width" in inputs:
            candidates["width"].append({**binding_base, "input_name": "width"})
        if "height" in inputs:
            candidates["height"].append({**binding_base, "input_name": "height"})

        frame_input = next(
            (
                name for name in (
                    "length", "frames", "num_frames", "video_frames",
                    "frame_count", "video_length",
                )
                if name in inputs
            ),
            None,
        )
        if frame_input and (
            "video" in node_type or "latent" in node_type or "frame" in node_type
        ):
            candidates["frames"].append({**binding_base, "input_name": frame_input})

    def choose(key: str, *, preferred_title: str | None = None, preferred_type: str | None = None):
        options = candidates[key]
        if preferred_title:
            preferred = [
                item for item in options
                if preferred_title in title_for(workflow[item["node_id"]])
            ]
            if len(preferred) == 1:
                return preferred[0]
        if preferred_type:
            preferred = [
                item for item in options
                if preferred_type in str(workflow[item["node_id"]].get("class_type", "")).lower()
            ]
            if len(preferred) == 1:
                return preferred[0]
        return options[0] if len(options) == 1 else None

    suggestions: dict[str, dict[str, str]] = {}
    selected = {
        "prompt": choose("prompt", preferred_title="positive"),
        "negative_prompt": choose("negative_prompt", preferred_title="negative"),
        "seed": choose("seed", preferred_type="sampler"),
        "width": choose("width", preferred_type="latent"),
        "height": choose("height", preferred_type="latent"),
        "frames": choose("frames", preferred_type="latent"),
    }

    # If width/height/frames share a single video-latent node, the class preference
    # above resolves all three. Otherwise only unambiguous individual candidates survive.
    for key, value in selected.items():
        if value:
            suggestions[key] = {
                "node_id": value["node_id"],
                "input_name": value["input_name"],
            }

    ambiguous = [
        key for key, options in candidates.items()
        if len(options) > 1 and key not in suggestions
    ]
    missing = [
        key for key, options in candidates.items()
        if not options and key not in suggestions
    ]
    return {
        "suggested_bindings": suggestions,
        "candidate_counts": {key: len(value) for key, value in candidates.items()},
        "ambiguous_fields": ambiguous,
        "missing_fields": missing,
    }
