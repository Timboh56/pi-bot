#!/bin/bash
# setup_testbench.sh - sets up a fresh Raspberry Pi (B+ or Zero 2 W) for
# testing servos and the BNO085 orientation sensor.
#
# Run it once:   bash setup_testbench.sh
# It reboots at the end. On a B+ it takes 20-40 minutes, so let it run.

set -e   # stop at the first error, so problems don't get hidden

echo "== 1/5  Updating the system (slow on a B+, please wait) =="
sudo apt update
sudo apt full-upgrade -y

echo "== 2/5  Turning on I2C (for the sensor and servo boards) =="
sudo raspi-config nonint do_i2c 0

# The BNO085 works best on a Pi with I2C at 400 kHz. Only add the line once.
CONFIG=/boot/firmware/config.txt
if ! grep -q "^dtparam=i2c_arm_baudrate=400000" "$CONFIG"; then
    echo "dtparam=i2c_arm_baudrate=400000" | sudo tee -a "$CONFIG" > /dev/null
fi

echo "== 3/5  Installing tools =="
sudo apt install -y i2c-tools python3-venv python3-gpiozero python3-smbus2 git

echo "== 4/5  Making a Python environment with the sensor library =="
if [ ! -d "$HOME/sensor-env" ]; then
    python3 -m venv --system-site-packages "$HOME/sensor-env"
fi
source "$HOME/sensor-env/bin/activate"
pip install --upgrade adafruit-circuitpython-bno08x

# Turn the environment on automatically at every login (only add this once).
if ! grep -q "sensor-env/bin/activate" "$HOME/.bashrc"; then
    echo 'source ~/sensor-env/bin/activate' >> "$HOME/.bashrc"
fi

echo "== 5/5  Done! Rebooting in 5 seconds =="
echo "After it restarts (wait ~3 minutes), log back in and run:  i2cdetect -y 1"
sleep 5
sudo reboot
