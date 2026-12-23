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
