"""
detect_server.py - runs on the Raspberry Pi 5 (not the robot).

Reads the robot's live camera stream over WiFi, runs YOLO object detection
on it, and serves a web page with the boxes drawn on, plus a live list of
what it sees.

Run on the Pi 5:
    source ~/yolo-env/bin/activate
    python detect_server.py
Then open:
    http://<pi5-name>.local:8001        (e.g. http://pi5.local:8001)

The robot must be running stream.py. Watch the video here instead of on
robot.local:8000, so the robot's WiFi only has to send one video stream.

The first run downloads the small YOLO model and converts it to NCNN (the
fastest format on a Pi). That takes a few minutes, once.
"""

import json
import os
import socketserver
import threading
import time
from http import server

import cv2
from ultralytics import YOLO

# ---------------- settings ----------------
ROBOT_STREAM = os.environ.get("ROBOT_STREAM", "http://robot.local:8000/stream.mjpg")
MODEL = "yolo26n"          # nano model: fastest. Try "yolo26s" for better accuracy
IMG_SIZE = 320             # detection size: 320 is fast; 640 sees small things better
CONFIDENCE = 0.40          # ignore detections less sure than this (0-1)
PORT = 8001
# ------------------------------------------


def load_model():
    """Load the NCNN version of the model, converting it the first time."""
    ncnn_dir = f"{MODEL}_ncnn_model"
    if not os.path.isdir(ncnn_dir):
        print(f"First run: downloading {MODEL} and converting it to NCNN (a few minutes)...")
        YOLO(f"{MODEL}.pt").export(format="ncnn", imgsz=IMG_SIZE)
    return YOLO(ncnn_dir, task="detect")


# ---------------- shared state ----------------
lock = threading.Condition()
latest_frame = None          # newest camera frame from the robot
frame_count = 0              # goes up with every frame from the robot
annotated_jpeg = None        # newest frame with boxes drawn, as JPEG
annotated_count = 0          # goes up with every new annotated frame
status = {"connected": False, "fps": 0.0, "objects": [], "time": 0}


def read_robot_stream():
    """Keep only the newest frame from the robot; reconnect if the stream drops."""
    global latest_frame, frame_count
    while True:
        cap = cv2.VideoCapture(ROBOT_STREAM)
        if not cap.isOpened():
            status["connected"] = False
            print(f"Can't reach {ROBOT_STREAM} - is stream.py running on the robot? Retrying...")
            time.sleep(3)
            continue
        print("Connected to the robot's camera.")
        status["connected"] = True
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            with lock:
                latest_frame = frame
                frame_count += 1
                lock.notify_all()
        cap.release()
        status["connected"] = False
        print("Lost the robot's stream. Reconnecting...")
        time.sleep(1)


def detect_loop(model):
    """Run YOLO on the newest frame, as fast as the Pi 5 can."""
    global annotated_jpeg, annotated_count
    last = time.monotonic()
    done = 0
    while True:
        # wait for a frame we haven't looked at yet (no point re-checking the same one)
        with lock:
            lock.wait_for(lambda: frame_count != done, timeout=1)
            if frame_count == done or latest_frame is None:
                continue
            frame, done = latest_frame, frame_count
        result = model(frame, imgsz=IMG_SIZE, conf=CONFIDENCE, verbose=False)[0]
        objects = [
            {"name": result.names[int(c)], "confidence": round(float(p), 2),
             "box": [round(float(v)) for v in xyxy]}
            for c, p, xyxy in zip(result.boxes.cls, result.boxes.conf, result.boxes.xyxy)
        ]
        ok, jpeg = cv2.imencode(".jpg", result.plot(), [cv2.IMWRITE_JPEG_QUALITY, 70])
        now = time.monotonic()
        fps = 1.0 / max(now - last, 1e-6)
        last = now
        with lock:
            if ok:
                annotated_jpeg = jpeg.tobytes()
                annotated_count += 1
            status.update(objects=objects, time=time.time(),
                          fps=round(0.8 * status["fps"] + 0.2 * fps, 1))
            lock.notify_all()


PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Robot vision</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body { background:#111; color:#eee; font-family:sans-serif; text-align:center; margin:0; padding:16px; }
  img { max-width:100%; border-radius:8px; }
  #info { max-width:640px; margin:14px auto; text-align:left; background:#1c1c1c;
          border-radius:10px; padding:12px 16px; line-height:1.5; }
  .muted { color:#888; font-size:13px; }
  .tag { display:inline-block; background:#2f8cff; color:#fff; border-radius:12px;
         padding:2px 10px; margin:3px 4px 0 0; font-size:14px; }
</style></head>
<body>
  <h2>Robot vision (YOLO)</h2>
  <img src="stream.mjpg" alt="Robot camera with detections">
  <div id="info"><div id="objects">Waiting for the robot's camera...</div>
    <div class="muted" id="meta"></div></div>
<script>
  async function refresh() {
    try {
      const d = await (await fetch('/detections', {cache: 'no-store'})).json();
      const box = document.getElementById('objects');
      if (!d.connected) box.textContent = "Can't reach the robot - is stream.py running?";
      else if (!d.objects.length) box.textContent = 'Nothing detected.';
      else box.innerHTML = d.objects.map(o =>
        '<span class="tag">' + o.name + ' ' + Math.round(o.confidence * 100) + '%</span>').join('');
      document.getElementById('meta').textContent = d.connected ? d.fps + ' detections per second' : '';
    } catch (e) {}
  }
  setInterval(refresh, 500); refresh();
</script>
</body></html>
""".encode()


class Handler(server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self._send(200, "text/html; charset=utf-8", PAGE)
        elif self.path == "/detections":
            with lock:
                body = json.dumps(status).encode()
            self._send(200, "application/json", body)
        elif self.path == "/stream.mjpg":
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=FRAME")
            self.end_headers()
            sent = -1
            try:
                while True:
                    with lock:
                        lock.wait_for(lambda: annotated_count != sent, timeout=2)
                        if annotated_count == sent:
                            continue
                        frame, sent = annotated_jpeg, annotated_count
                    self.wfile.write(b"--FRAME\r\nContent-Type: image/jpeg\r\n")
                    self.wfile.write(f"Content-Length: {len(frame)}\r\n\r\n".encode())
                    self.wfile.write(frame + b"\r\n")
            except (BrokenPipeError, ConnectionResetError):
                pass
        else:
            self.send_error(404)

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Server(socketserver.ThreadingMixIn, server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    model = load_model()
    threading.Thread(target=read_robot_stream, daemon=True).start()
    threading.Thread(target=detect_loop, args=(model,), daemon=True).start()
    print(f"Ready! Open http://{os.uname().nodename}.local:{PORT} (Ctrl+C to stop)")
    try:
        Server(("", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
