"""
Measures the distance to whatever is in front of the payload.

Reads lidar/points: one point per zone, x ahead, y left, z up. The VL53L9 has no driver yet (#169).
When it does, it should publish the same topic and nothing here changes.
"""

import math

import numpy as np
from payload_mission.node_utils import run
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import PointCloud2, Range
from sensor_msgs_py import point_cloud2


def nearest_ahead(points, lowest, highest):
    """
    Return the forward distance to the nearest point between two heights, or infinity.

    It uses every zone, because the centre ones look straight through the slit once lined up.
    """
    points = points[np.isfinite(points).all(axis=1)]
    points = points[(points[:, 2] > lowest) & (points[:, 2] < highest)]
    return float(points[:, 0].min()) if len(points) else math.inf


class LidarNode(Node):
    """Publishes drone_distance."""

    def __init__(self) -> None:
        super().__init__('lidar_node')
        self.height = self.declare_parameter('sensor_height', 0.071).value
        self.ignore_below = self.declare_parameter('ignore_below', 0.045).value
        self.ignore_above = self.declare_parameter('ignore_above', 0.120).value
        self.distance = self.create_publisher(Range, 'drone_distance', 10)
        self.create_subscription(
            PointCloud2, 'lidar/points', self.on_points, qos_profile_sensor_data)

    def on_points(self, message):
        """Reduce one frame to a distance."""
        points = point_cloud2.read_points_numpy(message, ('x', 'y', 'z')).reshape(-1, 3)
        distance = Range(header=message.header, radiation_type=Range.INFRARED)
        distance.min_range, distance.max_range = 0.05, 9.0
        distance.field_of_view = math.radians(54)
        distance.range = nearest_ahead(
            points, self.ignore_below - self.height, self.ignore_above - self.height)
        self.distance.publish(distance)


def main(args=None) -> None:
    run(LidarNode, args)


if __name__ == '__main__':
    main()
