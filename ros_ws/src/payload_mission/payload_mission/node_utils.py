"""Start-up and shut-down shared by every node in this package."""

import rclpy
from rclpy.executors import ExternalShutdownException


def run(node_class, args=None) -> None:
    """Spin one node until Ctrl-C or until launch stops it."""
    rclpy.init(args=args)
    node = node_class()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
