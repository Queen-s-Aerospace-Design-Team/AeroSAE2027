"""
Finds the drone's AprilTag.

Camera-agnostic: anything that publishes camera/image and camera/camera_info works (#154). On the
Pi that will be a separate camera driver; in simulation it is Gazebo.
"""

from cv_bridge import CvBridge
from geometry_msgs.msg import PoseStamped
import numpy as np
from payload_mission.node_utils import run
from payload_mission.tag_detector import TagDetector
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, Image
from std_msgs.msg import Bool


def quaternion(matrix):
    """Convert a rotation matrix to (x, y, z, w)."""
    m = matrix
    # Of the four equivalent formulas, use the one with the largest divisor.
    diagonal = [m[0, 0], m[1, 1], m[2, 2]]
    if sum(diagonal) > 0:
        w = np.sqrt(1 + sum(diagonal)) / 2
        return ((m[2, 1] - m[1, 2]) / (4 * w), (m[0, 2] - m[2, 0]) / (4 * w),
                (m[1, 0] - m[0, 1]) / (4 * w), w)
    i = int(np.argmax(diagonal))
    j, k = (i + 1) % 3, (i + 2) % 3
    q = [0.0, 0.0, 0.0, 0.0]
    q[i] = np.sqrt(1 + m[i, i] - m[j, j] - m[k, k]) / 2
    q[j] = (m[j, i] + m[i, j]) / (4 * q[i])
    q[k] = (m[k, i] + m[i, k]) / (4 * q[i])
    q[3] = (m[k, j] - m[j, k]) / (4 * q[i])
    return tuple(q)


class CameraNode(Node):
    """Publishes tag/pose when the tag is found, and tag/visible at every frame."""

    def __init__(self) -> None:
        super().__init__('camera_node')
        self.detector = TagDetector(
            self.declare_parameter('tag_id', 0).value,
            self.declare_parameter('tag_size', 0.090).value)
        # Ride out dropped frames for this long before calling the tag lost (#156).
        self.lost_time = self.declare_parameter('lost_time', 0.3).value
        self.last_seen = None
        self.info = None
        self.bridge = CvBridge()

        self.pose = self.create_publisher(PoseStamped, 'tag/pose', 10)
        self.visible = self.create_publisher(Bool, 'tag/visible', 10)
        self.create_subscription(
            CameraInfo, 'camera/camera_info', self.on_info, qos_profile_sensor_data)
        self.create_subscription(Image, 'camera/image', self.on_image, qos_profile_sensor_data)

    def on_info(self, message):
        self.info = message

    def on_image(self, message):
        """Look for the tag in one frame."""
        if self.info is None:
            return
        gray = self.bridge.imgmsg_to_cv2(message, 'mono8')
        found = self.detector.find(
            gray, np.array(self.info.k).reshape(3, 3), np.array(self.info.d))
        now = self.get_clock().now().nanoseconds * 1e-9
        if found is not None:
            self.last_seen = now
            position, rotation = found
            pose = PoseStamped(header=message.header)
            point, turn = pose.pose.position, pose.pose.orientation
            point.x, point.y, point.z = (float(v) for v in position)
            turn.x, turn.y, turn.z, turn.w = (float(v) for v in quaternion(rotation))
            self.pose.publish(pose)
        self.visible.publish(Bool(
            data=self.last_seen is not None and now - self.last_seen <= self.lost_time))


def main(args=None) -> None:
    run(CameraNode, args)


if __name__ == '__main__':
    main()
