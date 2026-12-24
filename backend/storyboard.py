from __future__ import annotations

from typing import Any


STYLES: dict[str, dict[str, Any]] = {
    "3d_story": {
        "visual": (
            "polished stylized 3D cartoon animation, expressive rounded characters, "
            "colorful cinematic environments, soft global illumination, smooth motion"
        ),
        "character": (
            "Maintain one protagonist across every shot: same face, hairstyle, outfit, "
            "body proportions and color palette. Do not redesign the character."
        ),
        "beats": [
            (
                "THE HOOK",
                "Show the most surprising visual clue connected to the story. Begin in the middle of an action and leave one clear question unanswered.",
                "No one expected {topic} to begin with a moment like this. But one small detail is about to change everything.",
            ),
            (
                "THE SETUP",
                "Introduce the protagonist, the location and the ordinary routine. Show one concrete action that makes the situation easy to understand.",
                "Before things changed, the character had a simple routine. Everything seemed normal, until {topic} entered the picture.",
            ),
            (
                "THE PROBLEM",
                "Show the first attempt to solve the situation failing. Make the obstacle visible and give the protagonist a readable emotional reaction.",
                "The first plan did not work. The character now had a bigger problem to solve, and there was no easy way around it.",
            ),
            (
                "THE TWIST",
                "Reveal one visual clue that changes the meaning of the earlier events. Show the protagonist noticing it.",
                "Then a surprising clue changed the way the character understood the problem. The real challenge was not what it first appeared to be.",
            ),
            (
                "THE PAYOFF",
                "Show the protagonist making a final choice and the visible consequence. End with a clean reaction shot that gives the story closure.",
                "One final decision brought the story to its ending. And the lesson behind {topic} was not what anyone expected.",
            ),
        ],
    },
    "stickman_comedy": {
        "visual": (
            "clean 2D stick figure animation, bold readable silhouettes, simple expressive "
            "faces, uncluttered illustrated backgrounds, smooth squash-and-stretch motion"
        ),
        "character": (
            "Use the same simple black stick figure, round head, facial marks and line "
            "thickness in every shot. Keep the design minimal and consistent."
        ),
        "beats": [
            (
                "THE SETUP",
                "The stick figure notices one unusual object or situation related to the story. Establish the gag in one glance.",
                "",
            ),
            (
                "THE BAD IDEA",
                "The stick figure confidently tries an obviously questionable solution. Make the intention and physical action readable.",
                "",
            ),
            (
                "ESCALATION",
                "The first mistake causes a bigger, simple-to-follow chain reaction. Keep the movement clear and the background uncluttered.",
                "",
            ),
            (
                "THE REVERSAL",
                "A small unexpected detail flips the situation. Show the stick figure realizing what went wrong.",
                "",
            ),
            (
                "THE PUNCHLINE",
                "Deliver one clear visual joke. Hold the final pose briefly so the audience can read the punchline.",
                "",
            ),
        ],
    },
    "stickman_history": {
        "visual": (
            "colorful 2D stick figure historical explainer, clean outlines, clear "
            "illustrated locations, period-appropriate props and educational animation"
        ),
        "character": (
            "Keep the narrator stick figure consistent. Historical people, uniforms, "
            "maps, buildings and props must be based on verified details supplied by the creator."
        ),
        "beats": [
            (
                "THE SETTING",
                "Establish the verified year, place and groups involved. Use a simple map or period-appropriate establishing shot.",
                "To understand {topic}, first establish when and where it happened, and who was involved.",
            ),
            (
                "THE TRIGGER",
                "Show the documented event or decision that started the situation. Avoid inventing dialogue or motives.",
                "Next, explain the verified event or decision that set the story in motion.",
            ),
            (
                "THE CONFLICT",
                "Show the main sides, their documented goals and the central disagreement. Keep labels factual and readable.",
                "The central conflict involved different goals and decisions. Explain what each side wanted using documented evidence.",
            ),
            (
                "THE TURNING POINT",
                "Depict the documented turning point and its immediate consequences. Keep the timeline in the correct order.",
                "A key turning point changed what happened next. Show the cause, the event and its immediate consequences.",
            ),
            (
                "THE OUTCOME",
                "Show the documented outcome and its historical significance. End with a clear visual summary, not an invented moral.",
                "Finally, explain the documented outcome and why {topic} is remembered today.",
            ),
        ],
    },
}


def build_storyboard(topic: str, style: str, duration: int = 45) -> dict[str, Any]:
    topic = topic.strip()
    if len(topic) < 3:
        raise ValueError("Topic must contain at least three characters.")
    if style not in STYLES:
        raise ValueError("Choose 3d_story, stickman_comedy or stickman_history.")
    if not 15 <= duration <= 150:
        raise ValueError("Duration must be between 15 and 150 seconds.")

    guide = STYLES[style]
    scene_count = len(guide["beats"])
    base_seconds, remainder = divmod(duration, scene_count)
    scenes = []
    for index, (label, visual_direction, narration_template) in enumerate(guide["beats"]):
        seconds = base_seconds + (1 if index < remainder else 0)
        narration = narration_template.format(topic=topic) if narration_template else ""
        prompt = (
            f"{guide['visual']}. Story subject: {topic}. "
            f"Scene {index + 1} of {scene_count}: {label}. "
            f"Action: {visual_direction} {guide['character']} "
            "Use one continuous shot with a single readable action, expressive emotion, "
            "clear foreground and background, stable composition and intentional camera framing. "
            "Keep the protagonist and all essential action within the central 9:16 safe area; "
            "Neural Studio will crop the native landscape render into a vertical video. "
            "No text, subtitles, logos or watermark."
        )
        scenes.append({
            "id": f"scene-{index + 1}",
            "label": label,
            "seconds": seconds,
            "visual_direction": visual_direction,
            "narration": narration,
            "prompt": prompt,
        })

    voiceover_script = " ".join(
        scene["narration"] for scene in scenes if scene["narration"]
    )
    notice = (
        "History storyboard template only. Verify years, names, places, causes and outcomes against reliable sources before publishing."
        if style == "stickman_history"
        else (
            "Comedy format uses visual storytelling without voiceover."
            if style == "stickman_comedy"
            else "Narration is a first-draft template. Edit it to match the final visuals before recording."
        )
    )
    return {
        "title": topic[:90],
        "style": style,
        "duration_seconds": duration,
        "character_bible": guide["character"],
        "voiceover_script": voiceover_script,
        "scenes": scenes,
        "notice": notice,
        "is_template": True,
    }
