from __future__ import annotations

from typing import Any


STYLES = {
    "3d_story": {
        "visual": "polished stylized 3D cartoon animation, expressive rounded characters, colorful cinematic environments, soft global illumination, vertical mobile composition",
        "character": "Keep one recurring protagonist with the same face, hairstyle, clothing, body proportions and color palette in every shot.",
        "beats": [
            ("THE HOOK", "Open on the most surprising visual moment. Create an unanswered question."),
            ("THE SETUP", "Introduce the main character, place and ordinary situation with one clear action."),
            ("THE PROBLEM", "A specific obstacle disrupts the character's plan. Show the reaction clearly."),
            ("THE TWIST", "Reveal an unexpected consequence or clever reversal. Keep the action easy to read."),
            ("THE PAYOFF", "Resolve the story with a memorable final visual and a brief reaction hold."),
        ],
    },
    "stickman_comedy": {
        "visual": "clean 2D stick figure animation, bold readable silhouettes, simple expressive faces, uncluttered illustrated backgrounds, smooth squash-and-stretch motion",
        "character": "Use the same simple black stick figure, round head, facial marks and line thickness throughout every shot.",
        "beats": [
            ("THE SETUP", "A stick figure notices one unusual object or situation. Establish the gag clearly."),
            ("THE BAD IDEA", "The character tries an overconfident solution. Make the action readable."),
            ("ESCALATION", "A small mistake causes a bigger visual chain reaction."),
            ("THE REVERSAL", "An unexpected detail turns the situation around."),
            ("THE PUNCHLINE", "End on one clear visual joke and hold the reaction briefly."),
        ],
    },
    "stickman_history": {
        "visual": "colorful 2D stick figure historical explainer, clean outlines, illustrated historical locations, educational animation aesthetic",
        "character": "Keep the narrator stick figure consistent; historical characters and props should match the era specified by the creator.",
        "beats": [
            ("THE SETTING", "Establish the place, period and main people using creator-supplied historical details."),
            ("THE TRIGGER", "Show the event or decision that starts the story."),
            ("THE CONFLICT", "Depict the central problem and the competing goals."),
            ("THE ESCALATION", "Show the consequences becoming more complicated."),
            ("THE OUTCOME", "Explain the documented result and why the event is remembered."),
        ],
    },
}


def build_storyboard(topic: str, style: str, duration: int = 45) -> dict[str, Any]:
    topic = topic.strip()
    if len(topic) < 3:
        raise ValueError("Topic must contain at least three characters.")
    if style not in STYLES:
        raise ValueError("Choose 3d_story, stickman_comedy or stickman_history.")

    guide = STYLES[style]
    count = len(guide["beats"])
    base, remainder = divmod(duration, count)
    scenes = []
    for index, (label, beat) in enumerate(guide["beats"]):
        seconds = base + (1 if index < remainder else 0)
        prompt = (
            f"{guide['visual']}. Story subject: {topic}. "
            f"Scene beat: {label}. {beat} {guide['character']} "
            "One continuous shot with a distinct visible action, expressive emotion, "
            "clear foreground and background, stable composition, cinematic lighting. "
            "Vertical 9:16 framing. No text, subtitles, logos or watermark."
        )
        narration = (
            f"{beat} This scene is about {topic}."
            if style != "stickman_comedy" else ""
        )
        scenes.append({
            "id": f"scene-{index + 1}",
            "label": label,
            "seconds": seconds,
            "narration": narration,
            "prompt": prompt,
        })

    result = {
        "title": topic[:90],
        "style": style,
        "character_bible": guide["character"],
        "scenes": scenes,
        "notice": (
            "Template-based storyboard. For history topics, replace generic narration "
            "with verified facts before publishing."
            if style == "stickman_history"
            else "Template-based storyboard. Review and edit each scene before generation."
        ),
    }
    return result
