"""
The link to the ESP32: wheels, radio messages and power. Placeholder, moved from mcu_pi.

The topics are fixed here so the rest of the mission can be built against them. Reading and writing
the serial port is still to do: #112 (framing), #117 (messages) and #119 (this node). Those modules
go in comms/.
"""

from geometry_msgs.msg import Twist
from payload_mission.node_utils import run
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Bool, Empty, UInt8


class Esp32CommsNode(Node):
    """Declares the ESP32's topics. Nothing is sent or received yet."""

    def __init__(self) -> None:
        super().__init__('esp32_comms_node')
        self.port = self.declare_parameter('port', '/dev/mcu_pi').value
        self.baud_rate = self.declare_parameter('baud_rate', 115200).value
        self.post_open_settle = self.declare_parameter('post_open_settle_s', 2.0).value
        self.track_width = self.declare_parameter('track_width_m', 0.101).value
        self.wheel_radius = self.declare_parameter('wheel_radius_m', 0.020).value
        self.max_wheel_speed = self.declare_parameter('max_wheel_speed_mm_s', 178.0).value
        self.send_rate = self.declare_parameter('send_rate_hz', 20.0).value
        self.cmd_timeout = self.declare_parameter('cmd_timeout_s', 0.5).value
        simulated = self.declare_parameter('simulated', False).value

        # Pi to ESP32.
        self.create_subscription(Twist, 'cmd_vel', self.on_cmd_vel, 10)
        self.create_subscription(Empty, 'radio/clear_to_take_off', self.on_clear_to_take_off, 10)
        self.create_subscription(Empty, 'request_sleep', self.on_request_sleep, 10)

        # ESP32 to Pi. Gazebo publishes wheel_state itself.
        if not simulated:
            self.wheel_state = self.create_publisher(JointState, 'wheel_state', 10)
        self.mcu_fault = self.create_publisher(UInt8, 'mcu_fault', 10)
        self.latched = self.create_publisher(Bool, 'latched', 10)
        self.landed = self.create_publisher(Empty, 'radio/landed', 10)
        self.wake = self.create_publisher(Empty, 'radio/wake', 10)

        if simulated:
            self.get_logger().info('Simulation: Gazebo drives the wheels. Publish radio/landed, '
                                   'radio/wake and latched by hand.')
        else:
            self.get_logger().error('The serial link is not written yet (#119): '
                                    'the wheels will not move.')

    def on_cmd_vel(self, message):
        """TODO (#119): convert to wheel speeds and send SET_WHEEL_SPEED."""

    def on_clear_to_take_off(self, message):
        """TODO (#166): ask the ESP32 to radio the drone that it can take off."""

    def on_request_sleep(self, message):
        """TODO (#170): ask the ESP32 to cut the Pi's power, once the Pi has shut down."""


def main(args=None) -> None:
    run(Esp32CommsNode, args)


if __name__ == '__main__':
    main()
