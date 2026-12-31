# 🤖 Claude-powered Raspberry Pi rover

<p align="center">
  <img src="docs/robot.png" width="500" alt="3D render of the robot: a rounded cream shell with a screen window and three round openings on the front, side vents, and black wheels">
  <br>
  <em>Render of shell design B, from the 3D models in <a href="stl/">stl/</a>. Colors are illustrative.</em>
</p>

A small two-wheeled robot built on a Raspberry Pi. You drive it from a web page
on your phone or computer with live camera video, and it can ask Claude what it
sees. A Raspberry Pi 5 can also run YOLO object detection on the robot's video.

The longer-term goal is a robot that explores a room by itself, remembers what
it found, and does simple tasks you ask for.

---

## Features

- **Live video + driving from a browser:** arrow keys or on-screen buttons
  (hold to move, release to stop), with a drive-speed slider.
- **"What am I looking at?"** Every 10 seconds (switchable on/off) the robot
  sends a photo to Claude and shows the answer on the page. It uses Claude
  Haiku, roughly 7 cents an hour while switched on.
- **Safety watchdog:** the motors stop within half a second if the browser
  stops sending commands (key released, tab closed, WiFi dropped).
- **Low-lag stream:** frame-rate cap, light JPEG compression, and always the
  newest frame, so the delay can't build up.
- **Wheel trim** to make it drive straight.
- **Autonomous agent mode** (`agent.py`): give it a task in plain English and
  Claude drives it one look, think and move step at a time.
- **YOLO object detection on a Pi 5** (`detect_server.py`): boxes and labels
  drawn on the robot's video, about 10 times a second.

---

## Hardware

### Robot (version 2)
| Part | Notes |
|---|---|
| Raspberry Pi Zero 2 W (with header) | The robot's computer, with WiFi built in |
| Adafruit DC & Stepper Motor HAT | Drives the two wheel motors (I2C `0x60`/`0x70`) |
| Adafruit Mini Robot Rover Chassis (2WD) | Chassis, 2 DC motors, caster |
| Raspberry Pi Camera Module 3 Wide | ~120° view; needs the **Pi Zero camera cable** |
| 4 × AA battery holder with switch | Powers the **motors only** |
| USB power bank (18.5 Wh) | Powers the **Pi** |
| microSD card (32 GB) | Raspberry Pi OS Lite |

### Planned / in progress
| Part | Purpose |
|---|---|
| SparkFun Qwiic SHIM | No-solder I2C connector under the HAT |
| BNO085 IMU (`0x4A`) | Accurate heading, for turning and position tracking |
| VL53L1X distance sensor (`0x29`) | Auto-stop before hitting things |
| 0.96" SSD1306 128×64 OLED (`0x3C`) | Status, eyes and Claude's answers on the robot |
| MG90S micro servos + PCA9685 driver (`0x40`) | Pan-tilt camera head |
| 3D-printed shell | Two designs: A (sleek rover) and B (cute character) |

### Helpers
- **Raspberry Pi 5:** runs YOLO detection on the robot's video stream.
- **Raspberry Pi B+:** test bench for servos (its pins aren't covered by a HAT).

All the I2C devices share one Qwiic chain: SHIM → IMU → distance sensor → OLED.

---

## Files

| File | Runs on | What it does |
|---|---|---|
| `robot_hw.py` | Robot | Hardware layer: motors, camera photos, distance sensor, safety limits. Run it directly to test and calibrate the motors. |
| `stream.py` | Robot | Web server: live video, driving controls, speed slider and Claude captions. |
| `robot_app.html` | Robot | The web page `stream.py` serves. It's re-read on every page load, so edits show up when you refresh. |
| `agent.py` | Robot | Autonomous mode: Claude drives the robot to do a task. |
| `display.py` | Robot | OLED screen support (eyes, status, captions). *Not wired in yet.* |
| `detect_server.py` | Pi 5 | YOLO detection on the robot's stream, with its own web page. |
| `lib/` | Robot / test bench | Classes for the distance sensor, IMU and servos. Not used by `robot_hw.py` yet. |
| `bench/` | Test bench | Live hardware checks for each device (see below). |
| `tests/` | Any computer | Unit tests for `lib/`, using fake hardware. |

---

## Setup (robot)

1. **Flash the SD card** with Raspberry Pi Imager: Raspberry Pi OS Lite. Under
   **Edit settings**, set hostname `robot`, a username and password, your
   WiFi (2.4 GHz, country `US`), and enable SSH.
2. **SSH in:** `ssh <user>@robot.local`
3. **Install:**
   ```bash
   sudo apt update && sudo apt full-upgrade -y
   sudo raspi-config nonint do_i2c 0
   sudo apt install -y python3-picamera2 python3-requests python3-venv i2c-tools git
   python3 -m venv --system-site-packages ~/robot-env
   echo 'source ~/robot-env/bin/activate' >> ~/.bashrc
   source ~/robot-env/bin/activate
   pip install adafruit-circuitpython-motorkit adafruit-circuitpython-vl53l1x
   sudo reboot
   ```
4. **Check the hardware:**
   ```bash
   i2cdetect -y 1                 # 60 and 70 = Motor HAT
   rpicam-hello --list-cameras    # should list imx708_wide
   ```
5. **Get the code** into `~/code/robot` (clone this repo, or copy with `scp`).
6. **Claude API key** (from console.anthropic.com; billed separately from a
   Claude.ai subscription). Set a monthly spend limit in the Console.
   ```bash
   echo 'export ANTHROPIC_API_KEY="sk-ant-..."' >> ~/.bashrc
   ```
   ⚠️ Never commit your API key to this repo.

---

## Running it

### Drive from your browser
```bash
cd ~/code/robot
python stream.py
```
Open **http://robot.local:8000**, click the page once, then use the arrow keys or
buttons. Switch on "Claude" to get a description of the view every 10 seconds.

### Let Claude drive
```bash
python agent.py "look around and describe what you see"
```
Press **Ctrl+C** to stop at any time. Only one program can use the camera, so
stop `stream.py` first.

### YOLO on the Pi 5
On the Pi 5 (64-bit OS):
```bash
python3 -m venv ~/yolo-env && source ~/yolo-env/bin/activate
pip install ultralytics
python detect_server.py
```
Open **http://<pi5-name>.local:8001** while `stream.py` runs on the robot. The
first run downloads and converts the model, which takes a few minutes.

### Test the sensors and servos
On the Pi, from the repo's main folder. The wiring is at the top of each file.
```bash
pip install adafruit-circuitpython-bno08x adafruit-circuitpython-vl53l1x adafruit-extended-bus
python -m bench.imu
python -m bench.distance
python -m bench.servo
```

### Run the unit tests
No robot or extra packages needed:
```bash
python3 -m unittest
```

---

## Calibration and settings

At the top of `robot_hw.py`:
- `INVERT_LEFT` / `INVERT_RIGHT`: flip a wheel that spins backwards.
- `SECONDS_PER_90_DEG`: tune turns.
- `DRIVE_SPEED`, `TURN_SPEED`: motor power (0–1). Carpet needs more.

At the top of `stream.py`:
- `LEFT_TRIM` / `RIGHT_TRIM`: lower `LEFT_TRIM` if it veers right.
- `STREAM_FPS`, `STREAM_QUALITY`: lower these if the video lags.
- `UPSIDE_DOWN`: flip the camera picture.
- `ASK_EVERY_SECONDS`, `PROMPT`: Claude caption timing and question.

Restart `stream.py` after changing a setting in a `.py` file.

---

## BNO085 note: use software I2C

The Pi's built-in I2C hardware mishandles the BNO085's "clock stretching", which
shows up as `RuntimeError: ('Was not able to enable feature', ...)` even when
`i2cdetect` shows `4a`. A software I2C bus fixes it.

- **Test bench (bare Pi, B+ or Zero):** a separate bus 3 on pins 16 (SDA,
  GPIO 23) and 18 (SCL, GPIO 24). Add to `/boot/firmware/config.txt`, then reboot:
  ```
  dtoverlay=i2c-gpio,bus=3,i2c_gpio_sda=23,i2c_gpio_scl=24,i2c_gpio_delay_us=2
  ```
  `pip install adafruit-extended-bus`, check with `i2cdetect -y 3`, and use
  `I2C_BUS = 3` in `bench/imu.py`. Confirmed working.
- **Rover (Motor HAT covers the pins):** run the main bus 1 in software on
  pins 3 and 5, so the Qwiic SHIM chain and the HAT both use it (not yet tested):
  ```
  dtparam=i2c_arm=off
  dtoverlay=i2c-gpio,bus=1,i2c_gpio_sda=2,i2c_gpio_scl=3,i2c_gpio_delay_us=2
  ```
  Remove any `dtparam=i2c_arm=on` line, reboot, check `i2cdetect -y 1` shows
  `60`, `70` and `4a`, and set `I2C_BUS = 1`.

---

## Safety notes

- Keep the motor (AA) and Pi (USB) power supplies separate.
- Never power servos from the Pi's 5V or 3.3V pins. Use the AA pack, with a
  shared ground.
- Test motors with the wheels off the ground first.
- Keep cables, clothes and small pets' tails out of the way during autonomous runs.

---

## Roadmap

1. Add the IMU and distance sensor: accurate turns, straight driving and auto-stop.
2. OLED face/status screen.
3. Pan-tilt camera head with servos.
4. Labeled-arrow navigation: "go to the thing I can see".
5. Autonomous bedroom exploration with a memory/map, and "where did you see my shoes?"
6. Pi 5 tells the robot what to do based on YOLO (for example, stop for people or pets).
