# payload_mission

The code that runs on the payload's Raspberry Pi: it reads the sensors, decides what to do next, and tells the wheels
how to move. The mission itself is described on the wiki's
[Payload Overview](https://github.com/Queen-s-Aerospace-Design-Team/AeroSAE2027/wiki/Payload-Overview).

**Status:** the structure works, but some driving code isn't written. Today the payload drives to the black line and
stops there. See [What's left to write](#whats-left-to-write).

1. [How it fits together](#how-it-fits-together)
2. [Which file does what](#which-file-does-what)
3. [Run it](#run-it)
4. [The state machine](#the-state-machine)
5. [The nodes, and how to check each one](#the-nodes-and-how-to-check-each-one)
6. [What's left to write](#whats-left-to-write)
7. [Automated tests](#automated-tests)
8. [When something looks wrong](#when-something-looks-wrong)

## How it fits together

There are six nodes. Four each turn one sensor's raw data into a simple answer, such as "the drone is 0.5 m away". The
mission node collects those answers and is **the only one that drives the wheels**. The last node talks to the ESP32.

```mermaid
flowchart LR
    CAM([Camera]) --> C[camera_node] -->|Where is the tag?| M
    LID([Lidar]) --> L[lidar_node] -->|How far is the drone?| M
    LIN([Line sensor]) --> F[line_following_node] -->|Am I on the line?| M
    IMU([IMU]) --> I[imu_node] -->|Which way am I facing?| M
    M[mission_fsm_node] -->|cmd_vel| E[esp32_comms_node]
    E -->|wheels, latch, radio| M
    E <-.->|serial, not written yet| ESP([ESP32])
```

In simulation, Gazebo provides the sensor data and moves the wheels, so nothing goes through the ESP32.

## Which file does what

To understand the mission, read the first three in order. You can ignore the rest until you work on that part.

| File | What's in it |
| --- | --- |
| **The mission** | |
| `mission_fsm.py` | **Start here.** The list of states and the rules for moving between them. No ROS |
| `behaviours.py` | How the payload drives in each state: one short function per state. No ROS |
| `mission_fsm_node.py` | The ROS side: feeds topics into the two files above and publishes `cmd_vel` |
| **The sensors** | |
| `camera_node.py` | Camera image → tag position |
| `tag_detector.py` | The AprilTag math used by `camera_node` |
| `lidar_node.py` | Lidar points → distance to the drone |
| `line_following_node.py` | Line sensor → line found, notch found, steering |
| `line_logic.py` | The line math used by `line_following_node` |
| `imu_node.py` | Gyro → heading |
| **The rest** | |
| `esp32_comms_node.py` | The link to the ESP32. Its topics exist, but it sends nothing yet |
| `comms/` | Empty. The serial code goes here |
| `node_utils.py` | Start and stop code shared by every node |
| `config/payload_mission.yaml` | Every setting: speeds, timeouts, distances, tag size |
| `launch/payload_mission.launch.py` | Starts all six nodes |

The math is kept apart from the nodes so it can be tested without ROS or a robot.

## Run it

Everything here runs **inside the dev container**. Build once, and again after adding a file:

```bash
cd ~/AeroSAE2027/ros_ws && colcon build --symlink-install
```

Run `source ~/AeroSAE2027/ros_ws/install/setup.zsh` in every new terminal (`setup.bash` if you use bash).

```bash
# Terminal 1: Gazebo, with the payload facing the line
~/AeroSAE2027/sim/launch.sh --world dlz --payload 0.5,0.6,0
```
```bash
# Terminal 2: the mission
ros2 launch payload_mission payload_mission.launch.py sim:=true
```
```bash
# Terminal 3: pretend the drone has just landed
ros2 topic pub --once /payload_1/radio/landed std_msgs/msg/Empty
```

The payload drives forward for about 25 seconds and stops on the line. Terminal 2 prints each change and its reason:

```text
docked -> drive_off: the drone landed
drive_off -> follow_to_notch: found the line
```

Two minutes later it goes to `fault`, because line following isn't written. That's expected for now.

- **Topic names:** in simulation they start with `/payload_1`. On the real robot they have no prefix.
- **Second payload:** start the simulation with two `--payload` options, then launch the mission again with
  `name:=payload_2 search_turn:=left`.
- **Real robot:** leave out `sim:=true`. The wheels won't move until the serial link is written.

## The state machine

At any moment the payload is in exactly one **state**. The state decides how it drives, and the sensors decide when it
moves to the next one.

```mermaid
stateDiagram-v2
    [*] --> docked
    docked --> drive_off: drone landed
    drive_off --> follow_to_notch: line found
    follow_to_notch --> sleep: on a notch
    sleep --> wake_check: wake message
    docked --> wake_check: wake message after a reboot
    wake_check --> follow_and_search: on a notch
    follow_and_search --> look_for_drone: drove 0.3 m
    look_for_drone --> follow_and_search: nothing seen in 5 s
    look_for_drone --> approach: drone seen
    approach --> follow_and_search: lost it for 1 s
    approach --> insert: close and lined up
    insert --> approach: no latch in 5 s
    insert --> docked: latched
```

| State | What the payload does | Goes to `fault` if | Driving written? |
| --- | --- | --- | --- |
| `docked` | Waits on the drone. Also where it starts after booting | | Doesn't move |
| `drive_off` | Drives straight until it sees the line | No line in 60 s | **Yes** |
| `follow_to_notch` | Follows the line to a corner notch | No notch in 120 s | No |
| `sleep` | Waits for the drone to come back | | Doesn't move |
| `wake_check` | Confirms it's on a notch | Not on a notch within 5 s | Doesn't move |
| `follow_and_search` | Follows the line to the next place to look | Drone not found within 180 s of waking | No |
| `look_for_drone` | Turns 90° into the zone and looks | Same 180 s limit | No |
| `approach` | Drives at the drone and lines up with the slit | Not lined up in 60 s | No |
| `insert` | Pushes the rod into the slit | Missed 3 times | No |
| `fault` | Stops, and stays stopped until the node is restarted | | Doesn't move |

An ESP32 fault also sends every state except `docked` and `sleep` to `fault`. All of these numbers are settings in
`config/payload_mission.yaml`.

### What the code does, 20 times a second

`tick()` in `mission_fsm_node.py` repeats these steps:

1. **Collect** the newest answer from each sensor. A sensor that has been silent for 0.5 s counts as seeing nothing.
2. **Decide.** `MissionFsm.update()` in `mission_fsm.py` checks the rules for the current state and may move to another.
3. **Drive.** `command()` in `behaviours.py` runs that state's function, which returns a forward speed and a turn rate.
4. **Publish** the result on `cmd_vel`.

### To change something

- **When** it changes state: edit `_next()` in `mission_fsm.py`.
- **How** it drives in a state: edit that state's function in `behaviours.py`.
- A speed, time or distance: edit `config/payload_mission.yaml`.

### Try it by hand

You can walk through the whole mission with no simulator by playing the part of the sensors. Close any running
simulation first.

```bash
# Terminal 1: only the state machine. Watch the changes here
ros2 run payload_mission mission_fsm_node
```

Paste these into terminal 2 **one block at a time**:

```bash
# docked -> drive_off
ros2 topic pub --once /radio/landed std_msgs/msg/Empty
```
```bash
# drive_off -> follow_to_notch
ros2 topic pub --once /line/detected std_msgs/msg/Bool '{data: true}'
```
```bash
# follow_to_notch -> sleep
ros2 topic pub --once /line/on_notch std_msgs/msg/Bool '{data: true}'
```
```bash
# sleep -> wake_check -> follow_and_search
ros2 topic pub --once /radio/wake std_msgs/msg/Empty && ros2 topic pub --once /line/on_notch std_msgs/msg/Bool '{data: true}'
```
```bash
# Put a drone 0.2 m ahead, perfectly lined up. Nothing changes yet: it only looks at search stops
ros2 topic pub -r 10 /tag/visible std_msgs/msg/Bool '{data: true}' > /dev/null &
ros2 topic pub -r 10 /tag/pose geometry_msgs/msg/PoseStamped '{}' > /dev/null &
ros2 topic pub -r 10 /drone_distance sensor_msgs/msg/Range '{range: 0.2}' > /dev/null &
```
```bash
# Turn the wheels 0.4 m, then latch: -> look_for_drone -> approach -> insert -> docked
ros2 topic pub --once /wheel_state sensor_msgs/msg/JointState '{position: [0, 0]}'
ros2 topic pub --once /wheel_state sensor_msgs/msg/JointState '{position: [20, 20]}' && ros2 topic pub --once /latched std_msgs/msg/Bool '{data: true}'
```
```bash
# Clean up: stop the three background publishers
kill $(jobs -p)
```

## The nodes, and how to check each one

Start with the payload facing the drone, so every sensor has something to see:

```bash
# Terminal 1
~/AeroSAE2027/sim/launch.sh --world dlz
```
```bash
# Terminal 2
ros2 launch payload_mission payload_mission.launch.py sim:=true
```

Run the checks below in a third terminal. The "expect" values are for this starting position, and vary slightly.

### `camera_node`: where is the tag?

Looks for the drone's AprilTag (36h11 family, ID 0) in each image and works out its position from its size on screen.

| | Topic | Meaning |
| --- | --- | --- |
| Reads | `camera/image`, `camera/camera_info` | The picture, and the lens calibration |
| Publishes | `tag/visible` | True if the tag was seen in the last 0.3 s |
| | `tag/pose` | Tag position in metres **from the camera**: x right, y down, z ahead. Only sent when seen |

```bash
ros2 run rqt_image_view rqt_image_view /payload_1/camera/image        # see what the camera sees
ros2 topic echo /payload_1/tag/visible                                # expect: true
ros2 topic echo /payload_1/tag/pose --field pose.position             # expect: x 0.00, y -0.10, z 0.53
```

Within about 0.2 m of the drone the tag leaves the camera's view, so docking can't rely on it at the end.

### `lidar_node`: how far is the drone?

The lidar measures 54 × 42 points at once. This node drops points near the floor and above the dock, such as the
wings, then reports the nearest one left.

| | Topic | Meaning |
| --- | --- | --- |
| Reads | `lidar/points` | All the points: x ahead, y left, z up |
| Publishes | `drone_distance` | Distance ahead in metres. `inf` if nothing is there |

```bash
ros2 topic echo /payload_1/drone_distance --field range               # expect: about 0.50
ros2 run rqt_plot rqt_plot /payload_1/drone_distance/range            # graph it
ros2 run rviz2 rviz2 -f payload_1/lidar_link                          # see the points in 3D
```

In RViz, click **Add**, open the **By topic** tab, then pick **PointCloud2** under `/payload_1/lidar/points`.

It reads about 2 cm short, because it takes the nearest of many slightly noisy points. It also can't tell a drone from
any other object at that height.

### `line_following_node`: am I on the line?

The line sensor is a row of 8 detectors facing the floor. Each reading runs from 0 (white) to 1 (black), listed from
the robot's left to its right. In simulation the node makes these readings from a small camera image.

| | Topic | Meaning |
| --- | --- | --- |
| Reads | `line_sensor/image` (simulation) or `line_sensor/readings` (real robot) | The floor under the sensor |
| Publishes | `line_sensor/readings` (simulation only) | The 8 readings |
| | `line/detected` | True if any reading is 0.5 or more |
| | `line/on_notch` | True on a corner notch. **Always false for now** |
| | `line/position` | Where the line is, -1 left to +1 right. **Not sent yet** |
| | `line/cmd_vel` | How it would steer. A suggestion only. **Always stop for now** |

```bash
ros2 topic echo /payload_1/line_sensor/readings --field data          # expect: about 0.1 on white, 0.86 on the line
ros2 topic echo /payload_1/line/detected                              # expect: false here, true on the line
ros2 run rqt_plot rqt_plot '/payload_1/line_sensor/readings/data[3]'  # graph one detector (0 to 7)
ros2 run rqt_image_view rqt_image_view /payload_1/line_sensor/image   # the strip of floor it sees
```

To see it over the line, use the starting position from [Run it](#run-it) and send the landed message. Shadows raise
the readings in simulation: up to about 0.4 beside the drone.

### `imu_node`: which way am I facing?

Adds up the gyro's turning speed to get a heading. It starts at 0 wherever the payload is facing, and left is positive.
It drifts over time, so use it for a 90° turn and not for navigation.

| | Topic | Meaning |
| --- | --- | --- |
| Reads | `imu` | Turning speed |
| Publishes | `heading` | Radians turned since the node started. 90° left is 1.57 |

```bash
ros2 run rqt_plot rqt_plot /payload_1/heading/data                    # expect: flat at 0 until it turns
```

To make it turn, see [Check one node on its own](#check-one-node-on-its-own).

### `esp32_comms_node`: the wheels, latch and radio

Will pass messages between the Pi and the ESP32 over USB. **It only sets up the topics for now.**

| | Topic | Meaning |
| --- | --- | --- |
| Reads | `cmd_vel` | Drive command |
| | `radio/clear_to_take_off` | Tell the drone it can leave |
| | `request_sleep` | Cut the Pi's power |
| Publishes | `wheel_state` | Wheel positions from the encoders. Gazebo sends this in simulation |
| | `latched` | The rod is locked in the slit |
| | `radio/landed`, `radio/wake` | Messages from the drone |
| | `mcu_fault` | Anything but 0 is a fault |

In simulation, send `radio/landed`, `radio/wake` and `latched` yourself, as in [Try it by hand](#try-it-by-hand), with
`/payload_1` in front of the topic name.

### `mission_fsm_node`: what should I do next?

Runs [the state machine](#the-state-machine). It reads every answer above and publishes:

| Topic | Meaning |
| --- | --- |
| `cmd_vel` | Forward speed and turn rate |
| `mission_state` | The current state. Sent when it changes |
| `radio/clear_to_take_off` | Sent once, after latching |
| `request_sleep` | Sent once, on reaching the notch |

```bash
ros2 topic echo /payload_1/mission_state                              # expect: docked
ros2 topic echo /payload_1/cmd_vel                                    # what it's telling the wheels
```

### Check one node on its own

The mission node constantly sends its own drive commands, so you can't drive by hand while it runs. To test a sensor
while moving, stop terminal 2 and start only that sensor's node:

```bash
# Terminal 2: change imu_node to the one you want
ros2 run payload_mission imu_node --ros-args -r __ns:=/payload_1 -p use_sim_time:=true \
  --params-file ~/AeroSAE2027/ros_ws/src/payload_mission/config/payload_mission.yaml
```
```bash
# Terminal 3: turn left. Ctrl+C this, then run the next line to stop the payload
ros2 topic pub -r 10 /payload_1/cmd_vel geometry_msgs/msg/Twist '{angular: {z: 0.5}}'
ros2 topic pub --once /payload_1/cmd_vel geometry_msgs/msg/Twist
```

## What's left to write

Unwritten driving code stops the payload rather than guessing. `drive_off()` in `behaviours.py` is finished, as an
example to copy.

| What | Where | Issue |
| --- | --- | --- |
| Where the line is | `line_position()` in `line_logic.py` | #135 |
| Steering along the line, including corners | `steering()` in `line_logic.py` | #135 |
| Recognizing a notch | `on_notch()` in `line_logic.py` | #135 |
| Search turn, approach, insertion | `behaviours.py` | #168 |
| Serial link to the ESP32 | `esp32_comms_node.py`, `comms/` | #112, #117, #119 |
| Shutting down for sleep | `esp32_comms_node.py` | #170 |
| Lidar driver | New node that publishes `lidar/points` | #169 |
| Line sensor driver | New node that publishes `line_sensor/readings` | #120 |
| Camera and IMU drivers | New nodes that publish `camera/image`, `camera/camera_info` and `imu` | |

**Watch out for sleep:** the Pi is switched off, so it forgets everything and wakes up in `docked`. The ESP32 must keep
sending `radio/wake` until the state changes.

## Automated tests

These need no simulator and take a few seconds. Run them after any change:

```bash
cd ~/AeroSAE2027/ros_ws
colcon test --packages-select payload_mission && colcon test-result --verbose
```

| File | Checks |
| --- | --- |
| `test_mission_fsm.py` | Every move between states, including timeouts and faults |
| `test_sensors.py` | The tag, lidar and line math, using made-up data |
| `test_mission_node.py` | The whole mission over real topics, and that a fault stops the wheels |
| `test_flake8.py`, `test_pep257.py` | Code style |

## When something looks wrong

| Problem | Try |
| --- | --- |
| `Package 'payload_mission' not found` | Build, then source the setup file in that terminal |
| A topic exists but shows nothing | Check the `/payload_1` prefix, and that the simulation isn't paused |
| The payload won't move | `ros2 topic echo /payload_1/mission_state`. Most states don't drive yet |
| It's stuck in `fault` | Terminal 2 printed the reason. Restart the launch to clear it |
| A changed setting does nothing | Restart the launch. Settings are only read at startup |
| You want to see how the nodes connect | `ros2 run rqt_graph rqt_graph` |

`tag_detector.py` is adapted from `tag_pose.py` by Hayden Leeder.
