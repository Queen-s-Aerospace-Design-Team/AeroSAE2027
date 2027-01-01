"""
Turns gyro readings into a heading.

Reads `imu`. The MPU6050 has no driver yet; when it does, it should
publish the same topic. It has no compass, so the heading starts at zero and drifts slowly: use it
for the 90 degree search turns, not for navigation.
"""

from payload_mission.node_utils import run
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Imu
from std_msgs.msg import Float32


class ImuNode(Node):
    """Publishes heading in radians, left positive."""

    def __init__(self) -> None:
        super().__init__('imu_node')
        # TODO: measure this while the payload is still, instead of setting it by hand.
        self.bias = self.declare_parameter('gyro_z_bias', 0.0).value
        self.heading = 0.0
        self.last_time = None
        self.publisher = self.create_publisher(Float32, 'heading', 10)
        self.create_subscription(Imu, 'imu', self.on_imu, qos_profile_sensor_data)

    def on_imu(self, message):
        """Add up the turn rate."""
        time = message.header.stamp.sec + message.header.stamp.nanosec * 1e-9
        if self.last_time is not None:
            self.heading += (message.angular_velocity.z - self.bias) * (time - self.last_time)
        self.last_time = time
        self.publisher.publish(Float32(data=self.heading))


def main(args=None) -> None:
    run(ImuNode, args)


if __name__ == '__main__':
    main()
