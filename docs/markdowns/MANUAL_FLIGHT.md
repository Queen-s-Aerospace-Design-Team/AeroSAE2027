# Flying the Sim with an Xbox or PS5 Controller

For Windows + WSL with QGC v5.1.5. Do [SETUP.md](SETUP.md) first.

1. Connect the controller to your laptop (USB or Bluetooth).
2. In the dev container, start the sim:

   ```bash
   cd ~/AeroSAE2027 && ./scripts/simulateDepth.sh
   ```

3. Open QGC **on Windows**. In a second dev container terminal, connect the sim to it (needed after every sim restart):

   ```bash
   ~/PX4-Autopilot/build/px4_sitl_default/bin/px4-mavlink start -x -u 14600 -r 4000000 -f \
       -t $(getent ahostsv4 host.docker.internal | awk 'NR==1{print $1}') -o 14550
   ```

4. In QGC, click the logo → **Vehicle Configuration** → **Joystick** → **Calibrate** (first time only), then enable it. Leave the sticks centred at the first step, even if QGC says to lower the throttle.
5. Select **Position** mode. Hold the left stick down-right to arm, then push it up to take off.
