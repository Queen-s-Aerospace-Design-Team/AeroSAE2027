# Flying the Sim with an Xbox or PS5 Controller

Fly the simulated drone by hand: the controller talks to QGroundControl (QGC), QGC sends stick input to PX4, and you watch the drone move in both Gazebo and QGC.

```
Controller → QGC (Windows) → PX4 SITL (dev container) → Gazebo
                  ↑________________ telemetry __________|
```

Do [SETUP.md](SETUP.md) first. These steps are written for **Windows + WSL** with **QGC v5.1.5**; menus differ in other QGC versions.

**What has been tested:** the sim start and the QGC connection (steps 1 to 3) on Windows + WSL. The controller steps (4 to 7) come from the QGC v5.1.5 and PX4 source and have **not** been flown with a real controller yet. PS5 and native Linux are untested.

## 1. Connect the controller to Windows

- **Xbox:** USB cable, Xbox Wireless Adapter, or Bluetooth (hold the pair button on the controller).
- **PS5:** USB-C cable, or Bluetooth (with the controller off, hold **Create + PS** until the light bar flashes).

Use the **Windows** QGC, not the Linux AppImage inside WSL: the WSL kernel does not include Xbox or PlayStation controller drivers. Close Steam if it is running, as it can take over controllers.

## 2. Start the sim

With Docker Desktop running, open the repo in the dev container and run:

```bash
cd ~/AeroSAE2027/ros_ws && colcon build --symlink-install && source install/setup.zsh
cd ~/AeroSAE2027 && ./scripts/simulateDepth.sh
```

Wait for the Gazebo window and the `pxh>` prompt (about a minute).

## 3. Connect QGC

1. Open QGC on Windows.
2. In a **second** dev container terminal, tell PX4 to send telemetry to Windows:

   ```bash
   ~/PX4-Autopilot/build/px4_sitl_default/bin/px4-mavlink start -x -u 14600 -r 4000000 -f \
       -t $(getent ahostsv4 host.docker.internal | awk 'NR==1{print $1}') -o 14550
   ```

3. Within a few seconds QGC should show the vehicle and **Ready**.

Run this command again each time you restart the sim. You do not need a QGC comm link. If you made one for port 18570 earlier, it can stay, but turn it off if QGC behaves oddly.

## 4. Calibrate the controller (first time only)

1. In QGC, click the logo (top left) → **Vehicle Configuration** → **Joystick**.
2. Pick your controller in the drop-down. Check it is not still set to a radio you used before.
3. Click **Calibrate**, then **Ok** on the "Zero Trims" message.
4. **At the first step, leave both sticks centred and click Next.**

   > QGC will tell you to lower the throttle stick here. Don't, on a gamepad. The stick springs back to centre, and from reading the v5.1.5 code, holding it down at this step makes "stick fully down" mean 50% throttle, so the drone cannot descend.

5. Follow the rest of the prompts, holding each stick where asked until it moves on.
6. Answer **Yes** to "Enable it now?" (or tick **Enable**).

On the **Settings** tab, leave **Center stick is zero throttle** unticked.

## 5. Stick layout (Mode 2, the default)

| Stick | Up / Down | Left / Right |
|---|---|---|
| Left | Climb / descend (centre holds altitude) | Turn (yaw) |
| Right | Fly forward / back | Fly left / right |

## 6. Fly

1. In the QGC toolbar, click the flight mode (it starts as **Hold**) and choose **Position**.
2. **Arm:** hold the left stick **down and to the right** for about a second.
3. **Take off:** push the left stick up, above centre. Do this within about 10 seconds or PX4 disarms itself.
4. Fly gently. Let go of the sticks and the drone holds its position.
5. **Land:** hold the left stick down until the drone is on the ground.
6. **Disarm:** hold the left stick **down and to the left** (or wait a few seconds).

As you fly, the drone should move in Gazebo, and QGC's map, compass and altitude readout should follow. The map moves only a little, so zoom in.

**Optional buttons:** on the Joystick page's **Buttons** tab you can assign actions such as Arm, Disarm or a flight mode. Press a button on the controller to see which row is which.

## 7. Shut down

```
shutdown           # at the pxh> prompt
tmux kill-server   # in any dev container terminal
```

## Troubleshooting

| Problem | Try |
|---|---|
| QGC never shows the vehicle | Run the step 3 command again. Check Windows Firewall allows QGC. |
| Step 3 says an instance is already running on that port | It is already set up. Close and reopen QGC. |
| Controller missing from the drop-down | Check it shows in Windows (`Win + R`, `joy.cpl`), close Steam, restart QGC. |
| **Enable** is greyed out | Calibrate first (step 4). |
| Sticks move on screen but the drone ignores them | Check **Enable** is ticked and the mode is **Position**. |
| Won't arm, or won't descend | Recalibrate, leaving the sticks centred at the first step. |

### Native Linux (untested)

The dev container uses the host network, so skip the command in step 3. Plug the controller into the host and run QGC with `./scripts/launchQGC.sh`.
