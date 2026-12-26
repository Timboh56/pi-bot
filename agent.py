"""
agent.py - let Claude drive the robot.

Usage:
    python agent.py "find the red ball and stop in front of it"
    python agent.py            # asks you for a task

Claude gets four tools: look (take a photo), drive, turn, and finish.
It loops look -> think -> move until it calls finish or hits MAX_STEPS.
Press Ctrl+C at any time to stop the robot immediately.
"""

import base64
import os
import sys

import requests  # plain HTTP: works on every Pi, including the original Model B+

from robot_hw import Robot, MAX_DRIVE_SECONDS

API_URL = "https://api.anthropic.com/v1/messages"
MODEL = os.environ.get("ROBOT_MODEL", "claude-sonnet-5-5")
MAX_STEPS = 40          # hard cap on tool calls per task
KEEP_IMAGES = 3         # only the newest few photos are re-sent (saves time and money)

SYSTEM = f"""You are the brain of a small two-wheeled robot rover (about 15 cm long) driving on the floor.
You see through a wide-angle camera mounted on the front, low to the ground.

How to act:
- Start by calling look. Look again after every move or two; you are blind between photos.
- Moves are short: drive at most {MAX_DRIVE_SECONDS} seconds at a time (1 second is roughly 20-30 cm).
- Turns are approximate. Prefer small turns (15-45 degrees) and re-check with look.
- If a distance reading is provided, trust it over your visual estimate for what's directly ahead.
- Avoid stairs, edges, cables, pets and people's feet. If unsure, stop and look.
- When the task is done, or impossible, call finish with a short report of what you did and saw.
Keep your reasoning brief; each step should be one or two sentences."""

TOOLS = [
    {
        "name": "look",
        "description": "Take a photo with the front camera. Also returns the distance sensor reading if one is installed.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "drive",
        "description": f"Drive straight forward or backward for a number of seconds (max {MAX_DRIVE_SECONDS}). "
                       "Forward moves stop automatically if an obstacle is too close.",
        "input_schema": {
            "type": "object",
            "properties": {
                "direction": {"type": "string", "enum": ["forward", "backward"]},
                "seconds": {"type": "number", "minimum": 0.1, "maximum": MAX_DRIVE_SECONDS},
            },
            "required": ["direction", "seconds"],
        },
    },
    {
        "name": "turn",
        "description": "Spin in place left or right by roughly the given number of degrees (max 180).",
        "input_schema": {
            "type": "object",
            "properties": {
                "direction": {"type": "string", "enum": ["left", "right"]},
                "degrees": {"type": "number", "minimum": 1, "maximum": 180},
            },
            "required": ["direction", "degrees"],
        },
    },
    {
        "name": "finish",
        "description": "Call when the task is complete or cannot be done.",
        "input_schema": {
            "type": "object",
            "properties": {"report": {"type": "string"}},
            "required": ["report"],
        },
    },
]


def run_tool(robot, name, args):
    """Execute one tool call; return the content for its tool_result."""
    if name == "look":
        jpeg = robot.look()
        d = robot.distance_cm()
        note = f"Distance sensor: {d:.0f} cm ahead." if d is not None else "No distance reading."
        return [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.b64encode(jpeg).decode()}},
            {"type": "text", "text": note},
        ]
    if name == "drive":
        return robot.drive(args["direction"], args["seconds"])
    if name == "turn":
        return robot.turn(args["direction"], args["degrees"])
    return "Unknown tool."


def prune_old_images(messages):
    """Replace all but the newest KEEP_IMAGES photos with a placeholder."""
    seen = 0
    for msg in reversed(messages):
        if msg["role"] != "user" or not isinstance(msg["content"], list):
            continue
        for block in msg["content"]:
            if block.get("type") != "tool_result" or not isinstance(block.get("content"), list):
                continue
            for i, part in enumerate(block["content"]):
                if part.get("type") == "image":
                    seen += 1
                    if seen > KEEP_IMAGES:
                        block["content"][i] = {"type": "text", "text": "[older photo removed]"}


def call_claude(api_key, messages):
    """One request to the Claude Messages API. Returns the parsed JSON response."""
    r = requests.post(
        API_URL,
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={"model": MODEL, "max_tokens": 1024, "system": SYSTEM,
              "tools": TOOLS, "messages": messages},
        timeout=120,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Claude API error {r.status_code}: {r.text[:500]}")
    return r.json()


def main():
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit("Set ANTHROPIC_API_KEY first (see README step 6).")
    task = " ".join(sys.argv[1:]) or input("What should the robot do? ")
    robot = Robot()
    messages = [{"role": "user", "content": task}]

    try:
        for step in range(MAX_STEPS):
            prune_old_images(messages)
            resp = call_claude(api_key, messages)
            content_blocks = resp["content"]
            messages.append({"role": "assistant", "content": content_blocks})

            for block in content_blocks:
                if block["type"] == "text" and block["text"].strip():
                    print(f"\n🤖 {block['text'].strip()}")

            if resp.get("stop_reason") != "tool_use":
                print("\n(Claude stopped without calling finish.)")
                break

            results, finished = [], False
            for block in content_blocks:
                if block["type"] != "tool_use":
                    continue
                name, args = block["name"], block.get("input", {})
                print(f"   → {name} {args}")
                if name == "finish":
                    print(f"\n✅ {args.get('report', '')}")
                    finished = True
                    content = "OK"
                else:
                    try:
                        content = run_tool(robot, name, args)
                    except Exception as e:
                        robot.stop()
                        content = f"Error: {e}"
                results.append({"type": "tool_result", "tool_use_id": block["id"], "content": content})

            if finished:
                break
            messages.append({"role": "user", "content": results})
        else:
            print(f"\nReached the {MAX_STEPS}-step limit; stopping.")
    except KeyboardInterrupt:
        print("\nStopped by you.")
    finally:
        robot.close()


if __name__ == "__main__":
    main()
