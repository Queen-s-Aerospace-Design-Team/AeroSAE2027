# payload_mission

Everything the payload decides for itself: the mission state machine, one node per sensor, and the link to the ESP32.
The mission is described on the wiki's
[Payload Overview](https://github.com/Queen-s-Aerospace-Design-Team/AeroSAE2027/wiki/Payload-Overview).

**This is a skeleton.** The nodes, topics, settings and state changes work. How the payload steers, docks and talks to
the ESP32 is still to be written; see [What's left](#whats-left).

## Run it

In simulation, inside the dev container:

```bash
cd ~/AeroSAE2027/ros_ws && colcon build --symlink-install && source install/setup.zsh
```

```bash
# Terminal 1: a payload in the landing zone, facing the line
~/AeroSAE2027/sim/launch.sh --world dlz --payload 0.5,0.6,0
# Terminal 2: its mission
ros2 launch payload_mission payload_mission.launch.py sim:=true
# Terminal 3: tell it the drone has landed, then watch it drive to the line
ros2 topic pub --once /payload_1/radio/landed std_msgs/msg/Empty
```

For a second payload, launch it again with `name:=payload_2 search_turn:=left`. On the real robot, leave out `sim:=true`;
topics then have no prefix.

## Nodes

| Node | Reads | Publishes |
| --- | --- | --- |
| `mission_fsm_node` | Everything below | `cmd_vel`, `mission_state`, `radio/clear_to_take_off`, `request_sleep` |
| `camera_node` | `camera/image`, `camera/camera_info` | `tag/pose`, `tag/visible` |
| `lidar_node` | `lidar/points` | `drone_distance` |
| `line_following_node` | `line_sensor/image` (sim) or `line_sensor/readings` | `line/detected`, `line/on_notch`, `line/position`, `line/cmd_vel` |
| `imu_node` | `imu` | `heading` |
| `esp32_comms_node` | `cmd_vel`, `radio/clear_to_take_off`, `request_sleep` | `wheel_state`, `mcu_fault`, `latched`, `radio/landed`, `radio/wake` |

- Only `mission_fsm_node` publishes `cmd_vel`. Other nodes suggest; it decides.
- Camera, lidar and IMU hardware drivers aren't here. Each should publish the topic its node already reads.
- Settings are in [`config/payload_mission.yaml`](config/payload_mission.yaml).

## Things to know

- **The Pi is off while the payload sleeps,** so it wakes up having forgotten everything and starts in `docked`. The
  ESP32 must keep sending `radio/wake` until the mission leaves that state.
- **The tag leaves the camera's view about 0.2 m from the drone.** The last stretch can't use it.
- **`drone_distance` reads about 2 cm short,** because it takes the nearest of many noisy zones.
- **`fault` stops the payload until the node is restarted.**

## What's left

| What | Where | Issue |
| --- | --- | --- |
| Line position | `line_logic.py`: `line_position()` | #135 |
| Line steering, including the corners | `line_logic.py`: `steering()` | #135 |
| Recognizing a notch | `line_logic.py`: `on_notch()` | #135 |
| Search turn, approach, insertion | `behaviours.py` | #168 |
| Serial link to the ESP32 | `esp32_comms_node.py`, `comms/` | #112, #117, #119 |
| Lidar driver | new node, publishes `lidar/points` | #169 |
| Line sensor driver | new node, publishes `line_sensor/readings` | #120 |
| Shutting down for sleep | `esp32_comms_node.py` | #170 |

An unwritten behaviour stops the robot rather than guessing. `drive_off()` in `behaviours.py` is finished, as an example.

## Test

```bash
colcon test --packages-select payload_mission && colcon test-result --verbose
```

`tag_detector.py` is adapted from `tag_pose.py` by Hayden Leeder.
