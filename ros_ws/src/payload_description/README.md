# payload_description

The payload robot's shape, sensors and Gazebo drive. It has no autonomy logic.

**To change a dimension or mass, edit [`config/payload.yaml`](config/payload.yaml).** Each value says whether it was
measured from Onshape or is a placeholder. Positions use Onshape's assembly origin, so CAD numbers copy straight across.

## Still placeholders

- **Wheels and caster:** not in the CAD or the BOM.
- **Rod:** not in the CAD. The latch isn't modelled.
- **Camera and lidar mounts:** the lidar is at the top of the rod, in line with the slit, and the camera is below it. The exact offsets are
  guesses. They follow the rod when its height changes.
- **Most masses.**
- **Line sensor height:** the CAD has it on top of the plate, where the plate blocks its view of the ground. The model
  puts it underneath, 3 mm above the ground.

## Use it

Inside the dev container, after `colcon build --symlink-install`:

```bash
ros2 launch payload_description description.launch.py rviz:=true   # look at it
colcon test --packages-select payload_description                  # check an edit
```

To drive it with the drone in Gazebo:

```bash
./sim/launch.sh --world dlz
ros2 topic pub -r 10 /payload_1/cmd_vel geometry_msgs/msg/Twist '{linear: {x: 0.1}}'
```

Add `--payload X,Y,YAW` to choose where it starts, and repeat it for a second payload (`payload_2`).

## Topics

Each topic starts with the robot's `name`, so two payloads can run together. `sim/launch.sh` names them `payload_1`,
`payload_2` and exposes the same topics in ROS 2.

| Topic | Contents |
| --- | --- |
| `<name>/cmd_vel` | Drive command (input) |
| `<name>/odom` | Position estimate from the wheels |
| `<name>/wheel_state` | Wheel position and speed, like the encoders |
| `<name>/camera/image`, `<name>/camera/camera_info` | Camera Module 3 Wide |
| `<name>/lidar/points` | VL53L9 stand-in, 54 × 42 zones |
| `<name>/line_sensor/image` | QTR-8RC stand-in: a strip image of the ground, left side of the image = robot's left |
| `<name>/imu` | MPU6050 |

TF frames are prefixed the same way, such as `payload_1/base_footprint` and `payload_1/camera_optical_frame`.
