"""Walks mission_fsm_node through the whole mission over real topics."""

import time

from geometry_msgs.msg import PoseStamped, Twist
from payload_mission.mission_fsm_node import MissionFsmNode
import pytest
import rclpy
from rclpy.executors import SingleThreadedExecutor
from sensor_msgs.msg import JointState, Range
from std_msgs.msg import Bool, Empty, UInt8


@pytest.fixture
def robot():
    rclpy.init(domain_id=77)
    node, tester = MissionFsmNode(), rclpy.create_node('tester')
    executor = SingleThreadedExecutor()
    executor.add_node(node)
    executor.add_node(tester)
    yield node, tester, executor
    executor.shutdown()
    node.destroy_node()
    tester.destroy_node()
    rclpy.shutdown()


def test_mission_over_topics(robot):
    node, tester, executor = robot
    heard = {'cmd_vel': [], 'radio/clear_to_take_off': [], 'request_sleep': []}
    for topic, kind in (('cmd_vel', Twist), ('radio/clear_to_take_off', Empty),
                        ('request_sleep', Empty)):
        tester.create_subscription(kind, topic, heard[topic].append, 10)
    publishers = {}

    def reach(state, **messages):
        """Repeat some messages until the node reaches a state."""
        for topic, message in messages.items():
            topic = topic.replace('__', '/')
            publishers.setdefault(topic, tester.create_publisher(type(message), topic, 10))
        end = time.monotonic() + 5
        while node.fsm.state.value != state:
            assert time.monotonic() < end, f'stuck in {node.fsm.state.value}, wanted {state}'
            for topic, message in messages.items():
                publishers[topic.replace('__', '/')].publish(message)
            executor.spin_once(timeout_sec=0.02)

    yes = Bool(data=True)
    tag = PoseStamped()
    tag.pose.position.z = 0.2
    close = Range(range=0.2)

    reach('drive_off', radio__landed=Empty())
    heard['cmd_vel'].clear()
    end = time.monotonic() + 1
    while not heard['cmd_vel'] and time.monotonic() < end:
        executor.spin_once(timeout_sec=0.02)
    assert heard['cmd_vel'][-1].linear.x == pytest.approx(node.drive_off_speed)

    reach('follow_to_notch', line__detected=yes)
    reach('sleep', line__on_notch=yes)
    reach('wake_check', radio__wake=Empty())
    reach('follow_and_search', line__on_notch=yes)
    turns = 0.5 / node.wheel_radius
    publisher = tester.create_publisher(JointState, 'wheel_state', 10)
    end = time.monotonic() + 5
    position = 0.0
    while node.fsm.state.value == 'follow_and_search' and time.monotonic() < end:
        publisher.publish(JointState(position=[position, position]))
        position = min(position + turns / 10, turns)
        executor.spin_once(timeout_sec=0.02)
    assert node.fsm.state.value == 'look_for_drone'
    reach('approach', tag__visible=yes)
    reach('insert', tag__visible=yes, tag__pose=tag, drone_distance=close)
    reach('docked', latched=yes)

    end = time.monotonic() + 1
    while not heard['radio/clear_to_take_off'] and time.monotonic() < end:
        executor.spin_once(timeout_sec=0.02)
    assert len(heard['radio/clear_to_take_off']) == 1
    assert len(heard['request_sleep']) == 1


def test_fault_stops_the_payload(robot):
    """A fault after a normal state change must stop the wheels, not crash the node."""
    node, tester, executor = robot
    commands = []
    tester.create_subscription(Twist, 'cmd_vel', commands.append, 10)
    landed = tester.create_publisher(Empty, 'radio/landed', 10)
    fault = tester.create_publisher(UInt8, 'mcu_fault', 10)

    def spin_until(done):
        end = time.monotonic() + 5
        while not done() and time.monotonic() < end:
            executor.spin_once(timeout_sec=0.02)
        assert done()

    spin_until(lambda: landed.get_subscription_count() and fault.get_subscription_count())
    landed.publish(Empty())
    spin_until(lambda: commands and commands[-1].linear.x > 0)
    fault.publish(UInt8(data=1))
    spin_until(lambda: node.fsm.state.value == 'fault')
    commands.clear()
    spin_until(lambda: len(commands) >= 3)
    assert all(c.linear.x == 0 and c.angular.z == 0 for c in commands[1:])
