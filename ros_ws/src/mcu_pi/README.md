# mcu_pi

> **Moving:** this package's contents are now in [`payload_mission`](../payload_mission), where `serial_bridge_node` is
> `esp32_comms_node`. Put new work there. This copy stays until everyone has switched.

Serial link between the Raspberry Pi 5 and a microcontroller.

## Build

```bash
cd ros_ws
source /opt/ros/jazzy/setup.bash
colcon build --packages-select mcu_pi --symlink-install
source install/setup.bash
```
