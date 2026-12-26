"""
stream.py - live camera view + drive controls in your web browser.

Run on the robot:
    python stream.py
Then open on your computer or phone:
    http://robot.local:8000

Controls (hold to move, release to stop):
    Up arrow    / ▲ button : forward
    Down arrow  / ▼ button : backward
    Left arrow  / ◀ button : rotate counter-clockwise
    Right arrow / ▶ button : rotate clockwise

Safety: the browser keeps re-sending the command while you hold a key or
button. If the robot stops hearing from it (released, tab closed, WiFi drop)
the motors stop within half a second.

Every 10 seconds it also sends the current camera frame to Claude with the
prompt "What am I looking at?" and shows the answer under the arrow buttons.
A switch on the page turns this on and off (it starts OFF, so nothing is
sent to Claude until you switch it on).
Needs ANTHROPIC_API_KEY set (see README). Uses Claude Haiku by default;
set ROBOT_MODEL to use a different model.

The web page itself lives in robot_app.html (keep it next to this file).
It is re-read on every page load, so edits show up when you refresh.

Press Ctrl+C to stop. Only one program can use the camera at a time,
so stop this before running agent.py.
"""

import base64
import html
import io
import json
import os
import socket
import socketserver
import threading
import time
from http import server
from threading import Condition

import requests
from libcamera import Transform
from picamera2 import Picamera2
from picamera2.encoders import MJPEGEncoder, Quality
from picamera2.outputs import FileOutput

import robot_hw
from robot_hw import Robot, DRIVE_SPEED, TURN_SPEED

SIZE = (640, 480)
PORT = 8000
UPSIDE_DOWN = True      # flip the picture 180 degrees
STREAM_FPS = 10         # frames per second; lower = less lag on slow WiFi
STREAM_QUALITY = Quality.LOW   # JPEG quality: VERY_LOW, LOW, MEDIUM, HIGH, VERY_HIGH
WATCHDOG_SECONDS = 0.5  # stop if no command arrives for this long

# Wheel trim: makes the robot drive straight. Restart stream.py after changing.
LEFT_TRIM = 0.8         # lower this if it veers RIGHT going forward
RIGHT_TRIM = 1.0        # lower this if it veers LEFT going forward

ASK_EVERY_SECONDS = 10
PROMPT = "What am I looking at?"
MODEL = os.environ.get("ROBOT_MODEL", "claude-haiku-5-5")
API_KEY = os.environ.get("ANTHROPIC_API_KEY")

HTML_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "robot_app.html")


def render_page():
    """Load robot_app.html and fill in its {{...}} values.

    It's read fresh on every page load, so you can edit robot_app.html and
    just refresh the browser - no need to restart stream.py.
    """
    with open(HTML_FILE, encoding="utf-8") as f:
        page = f.read()
    values = {
        "width": SIZE[0],
        "height": SIZE[1],
        "prompt": html.escape(PROMPT),
        "ask_every": ASK_EVERY_SECONDS,
        "drive_speed": f"{DRIVE_SPEED:.2f}",
    }
    for name, value in values.items():
        page = page.replace("{{" + name + "}}", str(value))
    return page.encode("utf-8")


if not os.path.exists(HTML_FILE):
    raise SystemExit(f"Can't find {HTML_FILE}. Copy robot_app.html next to stream.py.")


# ---------------- motors ----------------
robot = Robot(use_camera=False)   # stream.py owns the camera itself
motor_lock = threading.Lock()
last_cmd = 0.0
moving = False

# Use this file's trim. If robot_hw.py has its own trim, override it so the
# trim is applied exactly once; otherwise apply it here.
if hasattr(robot_hw, "LEFT_TRIM"):
    robot_hw.LEFT_TRIM, robot_hw.RIGHT_TRIM = LEFT_TRIM, RIGHT_TRIM
    L, R = 1.0, 1.0
else:
    L, R = LEFT_TRIM, RIGHT_TRIM

drive_speed = DRIVE_SPEED      # changed live by the slider on the web page
current_move = None


def wheel_power(name):
    """Left/right motor power for a move, using the current slider speed."""
    d, t = drive_speed, TURN_SPEED
    return {
        "forward":  (d * L, d * R),
        "backward": (-d * L, -d * R),
        "left":     (-t * L, t * R),     # rotate counter-clockwise
        "right":    (t * L, -t * R),     # rotate clockwise
    }.get(name)


def command(name):
    global last_cmd, moving, current_move
    with motor_lock:
        power = wheel_power(name)
        if power:
            robot._set(*power)
            moving, current_move = True, name
            last_cmd = time.monotonic()
        else:
            robot.stop()
            moving, current_move = False, None


def set_speed(value):
    """Set the drive speed (0-1). Takes effect immediately, even mid-move."""
    global drive_speed
    with motor_lock:
        drive_speed = round(max(0.0, min(1.0, value)), 2)
        caption["speed"] = drive_speed
        if moving and current_move in ("forward", "backward"):
            robot._set(*wheel_power(current_move))


def watchdog():
    global moving
    while True:
        time.sleep(0.1)
        with motor_lock:
            if moving and time.monotonic() - last_cmd > WATCHDOG_SECONDS:
                robot.stop()
                moving = False


threading.Thread(target=watchdog, daemon=True).start()


# ---------------- Claude: "What am I looking at?" ----------------
caption = {"text": "", "time": 0, "enabled": False, "speed": drive_speed}
claude_on = threading.Event()   # cleared = OFF (start off: nothing is sent until you switch it on)


def set_claude(on):
    if on and API_KEY:
        claude_on.set()
    else:
        claude_on.clear()
    caption["enabled"] = claude_on.is_set()


def ask_claude(jpeg):
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": API_KEY, "anthropic-version": "2023-06-01",
                 "content-type": "application/json"},
        json={
            "model": MODEL,
            "max_tokens": 300,
            "system": "You are looking through the front camera of a small floor robot. "
                      "Answer in 1-3 short sentences.",
            "messages": [{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                             "data": base64.b64encode(jpeg).decode()}},
                {"type": "text", "text": PROMPT},
            ]}],
        },
        timeout=60,
    )
    if r.status_code != 200:
        return f"(Claude API error {r.status_code}: {r.text[:200]})"
    return "".join(b.get("text", "") for b in r.json()["content"]).strip()


def claude_loop():
    if not API_KEY:
        caption.update(text="No ANTHROPIC_API_KEY set on the robot, so Claude is off. "
                            "See README step 7.", time=time.time())
        return
    while True:
        claude_on.wait()                      # sleeps here while the switch is OFF
        start = time.monotonic()
        with output.condition:
            frame = output.frame
        if frame:
            try:
                text = ask_claude(frame)
            except Exception as e:
                text = f"(Couldn't reach Claude: {e})"
            if claude_on.is_set():            # ignore a late answer if switched off meanwhile
                caption.update(text=text, time=time.time())
        # wait until the next photo is due, but stop waiting early if switched off
        while claude_on.is_set() and time.monotonic() - start < ASK_EVERY_SECONDS:
            time.sleep(0.2)


# ---------------- camera stream ----------------
class StreamingOutput(io.BufferedIOBase):
    """Holds only the newest JPEG frame (older ones are thrown away)."""
    def __init__(self):
        self.frame = None
        self.count = 0          # goes up by one with every new frame
        self.condition = Condition()

    def write(self, buf):
        with self.condition:
            self.frame = buf
            self.count += 1
            self.condition.notify_all()


class Handler(server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/index.html", "/robot_app.html"):
            page = render_page()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
        elif self.path == "/caption":
            body = json.dumps(caption).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/speed/"):
            try:
                set_speed(float(self.path[len("/speed/"):]))
                self.send_response(204)
            except ValueError:
                self.send_response(400)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        elif self.path in ("/claude/on", "/claude/off"):
            set_claude(self.path.endswith("/on"))
            self.send_response(204)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        elif self.path.startswith("/cmd/"):
            command(self.path[len("/cmd/"):])
            self.send_response(204)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        elif self.path == "/stream.mjpg":
            self.send_response(200)
            self.send_header("Cache-Control", "no-cache, private")
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=FRAME")
            self.end_headers()
            # Keep the network send buffer small, so frames can't pile up in it.
            # If the WiFi is slow, sending blocks briefly and we skip straight to
            # the newest frame instead of falling further and further behind.
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 32 * 1024)
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            sent = -1
            try:
                while True:
                    with output.condition:
                        output.condition.wait_for(lambda: output.count != sent, timeout=2)
                        if output.count == sent:
                            continue            # camera stalled; keep waiting
                        frame, sent = output.frame, output.count
                    self.wfile.write(b"--FRAME\r\n")
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(frame)))
                    self.end_headers()
                    self.wfile.write(frame)
                    self.wfile.write(b"\r\n")
            except (BrokenPipeError, ConnectionResetError):
                pass  # browser tab closed
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass  # keep the terminal quiet


class StreamingServer(socketserver.ThreadingMixIn, server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


cam = Picamera2()
flip = Transform(hflip=1, vflip=1) if UPSIDE_DOWN else Transform()
cam.configure(cam.create_video_configuration(
    main={"size": SIZE}, transform=flip, controls={"FrameRate": STREAM_FPS}))
output = StreamingOutput()
cam.start_recording(MJPEGEncoder(), FileOutput(output), quality=STREAM_QUALITY)
threading.Thread(target=claude_loop, daemon=True).start()

try:
    print(f"Wheel trim: LEFT_TRIM={LEFT_TRIM}  RIGHT_TRIM={RIGHT_TRIM}")
    print(f"Stream: {SIZE[0]}x{SIZE[1]} at {STREAM_FPS} fps, quality {STREAM_QUALITY.name}")
    print(f"Ready! Open http://robot.local:{PORT} on your computer. Ctrl+C to stop.")
    StreamingServer(("", PORT), Handler).serve_forever()
except KeyboardInterrupt:
    print("\nStopped.")
finally:
    robot.stop()
    cam.stop_recording()
