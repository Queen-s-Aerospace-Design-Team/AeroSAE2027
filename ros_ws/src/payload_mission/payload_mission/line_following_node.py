"""
Reads the line sensor and says how to stay on the line.

It only suggests a drive command, on line/cmd_vel. mission_fsm_node decides when to use it.
"""

from cv_bridge import CvBridge
from geometry_msgs.msg import Twist
import numpy as np
from payload_mission import line_logic
from payload_mission.node_utils import run
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from std_msgs.msg import Bool, Float32, Float32MultiArray

SENSORS = 8


def readings_from_strip(gray):
    """Turn the simulated strip image into 8 readings, as the QTR-8RC would give."""
    columns = np.asarray(gray).mean(axis=0) / 255.0
    return [float(1.0 - part.mean()) for part in np.array_split(columns, SENSORS)]


class LineFollowingNode(Node):
    """Publishes everything the mission needs to know about the line."""

    def __init__(self) -> None:
        super().__init__('line_following_node')
        self.threshold = self.declare_parameter('threshold', 0.5).value
        self.bridge = CvBridge()

        self.detected = self.create_publisher(Bool, 'line/detected', 10)
        self.on_notch = self.create_publisher(Bool, 'line/on_notch', 10)
        self.position = self.create_publisher(Float32, 'line/position', 10)
        self.command = self.create_publisher(Twist, 'line/cmd_vel', 10)

        # Simulation gives an image; the real QTR-8RC driver (#120) gives readings directly.
        self.readings = self.create_publisher(Float32MultiArray, 'line_sensor/readings', 10)
        self.create_subscription(
            Image, 'line_sensor/image', self.on_image, qos_profile_sensor_data)
        self.create_subscription(
            Float32MultiArray, 'line_sensor/readings', self.on_readings, 10)

    def on_image(self, message):
        gray = self.bridge.imgmsg_to_cv2(message, 'mono8')
        self.readings.publish(Float32MultiArray(data=readings_from_strip(gray)))

    def on_readings(self, message):
        """Work out the line's position and the steering for one set of readings."""
        readings = list(message.data)
        self.detected.publish(Bool(data=line_logic.line_detected(readings, self.threshold)))
        self.on_notch.publish(Bool(data=line_logic.on_notch(readings)))
        position = line_logic.line_position(readings)
        if position is not None:
            self.position.publish(Float32(data=float(position)))
        forward, turn = line_logic.steering(position)
        command = Twist()
        command.linear.x, command.angular.z = float(forward), float(turn)
        self.command.publish(command)


def main(args=None) -> None:
    run(LineFollowingNode, args)


if __name__ == '__main__':
    main()
