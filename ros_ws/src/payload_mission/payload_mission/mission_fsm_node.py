"""Runs the mission: feeds the state machine and is the only node that publishes cmd_vel."""

from dataclasses import fields
import math

from geometry_msgs.msg import PoseStamped, Twist
from payload_mission import behaviours
from payload_mission.mission_fsm import Config, Inputs, MissionFsm, State
from payload_mission.node_utils import run
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from sensor_msgs.msg import JointState, Range
from std_msgs.msg import Bool, Empty, Float32, String, UInt8


class MissionFsmNode(Node):
    """Turns topics into Inputs, runs MissionFsm, and acts on the state."""

    def __init__(self) -> None:
        super().__init__('mission_fsm_node')
        config = Config(**{
            field.name: self.declare_parameter(field.name, field.default).value
            for field in fields(Config)})
        rate = self.declare_parameter('rate_hz', 20.0).value
        self.sensor_timeout = self.declare_parameter('sensor_timeout', 0.5).value
        self.wheel_radius = self.declare_parameter('wheel_radius', 0.020).value
        turn = self.declare_parameter('search_turn', 'right').value
        if turn not in ('left', 'right'):
            raise ValueError(f"search_turn must be 'left' or 'right', not '{turn}'")
        self.turn_sign = 1 if turn == 'left' else -1
        self.drive_off_speed = self.declare_parameter('drive_off_speed', 0.05).value

        self.fsm = MissionFsm(config, self.now())
        self.latest = {}             # topic: (value, time received)
        self.events = set()          # radio messages since the last tick
        self.travelled = 0.0
        self.last_wheels = None
        self.state_heading = None

        # Sensors.
        self.listen(Bool, 'line/detected', lambda m: m.data)
        self.listen(Bool, 'line/on_notch', lambda m: m.data)
        self.listen(Twist, 'line/cmd_vel', lambda m: (m.linear.x, m.angular.z))
        self.listen(Bool, 'tag/visible', lambda m: m.data)
        self.listen(PoseStamped, 'tag/pose', lambda m: (
            m.pose.position.x, m.pose.position.y, m.pose.position.z))
        self.listen(Range, 'drone_distance', lambda m: m.range)
        self.listen(Float32, 'heading', lambda m: m.data)
        self.create_subscription(JointState, 'wheel_state', self.on_wheels, 10)
        # From the ESP32.
        self.listen(Bool, 'latched', lambda m: m.data)
        self.listen(UInt8, 'mcu_fault', lambda m: m.data != 0)
        for event in ('landed', 'wake'):
            self.create_subscription(
                Empty, f'radio/{event}', lambda _, event=event: self.events.add(event), 10)

        self.cmd_vel = self.create_publisher(Twist, 'cmd_vel', 10)
        # Late subscribers still get the current state.
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.state = self.create_publisher(String, 'mission_state', latched)
        # To the ESP32.
        self.clear_to_take_off = self.create_publisher(Empty, 'radio/clear_to_take_off', 10)
        self.request_sleep = self.create_publisher(Empty, 'request_sleep', 10)

        self.state.publish(String(data=self.fsm.state.value))
        self.create_timer(1.0 / rate, self.tick)

    def now(self):
        return self.get_clock().now().nanoseconds * 1e-9

    def listen(self, message_type, topic, convert):
        """Keep the newest value of a topic for read()."""
        def store(message):
            self.latest[topic] = (convert(message), self.now())
        self.create_subscription(message_type, topic, store, 10)

    def read(self, topic, default):
        """Return a topic's value, or the default if it has gone quiet."""
        value, received = self.latest.get(topic, (default, -math.inf))
        return value if self.now() - received <= self.sensor_timeout else default

    def on_wheels(self, message):
        """Add up the distance driven, as the average of the two wheels."""
        if len(message.position) < 2:
            return
        wheels = sum(message.position[:2]) / 2
        if self.last_wheels is not None:
            self.travelled += (wheels - self.last_wheels) * self.wheel_radius
        self.last_wheels = wheels

    def tick(self):
        """Run one step of the mission."""
        tag_visible = self.read('tag/visible', False)
        tag_position = self.read('tag/pose', (math.inf,) * 3)
        distance = self.read('drone_distance', math.inf)
        heading = self.read('heading', None)
        inputs = Inputs(
            landed='landed' in self.events,
            wake='wake' in self.events,
            line_detected=self.read('line/detected', False),
            on_notch=self.read('line/on_notch', False),
            tag_visible=tag_visible,
            tag_offset=tag_position[0],
            drone_distance=distance,
            travelled=self.travelled,
            latched=self.read('latched', False),
            # A fault is reported once, so it doesn't expire.
            mcu_fault=self.latest.get('mcu_fault', (False, 0.0))[0],
        )
        self.events.clear()

        before = self.fsm.state
        state = self.fsm.update(inputs, self.now())
        if state is not before:
            self.on_change(before, state, heading)

        forward, turn = behaviours.command(state, behaviours.Senses(
            turn_sign=self.turn_sign,
            drive_off_speed=self.drive_off_speed,
            line_command=self.read('line/cmd_vel', behaviours.STOP),
            heading=heading,
            state_heading=self.state_heading,
            tag_visible=tag_visible,
            tag_position=tag_position,
            drone_distance=distance,
        ))
        command = Twist()
        command.linear.x, command.angular.z = float(forward), float(turn)
        self.cmd_vel.publish(command)

    def on_change(self, before, state, heading):
        """Do whatever happens once, on entering a state."""
        text = f'{before.value} -> {state.value}: {self.fsm.reason}'
        # Two separate calls: rclpy raises an error if one line of code logs at two severities.
        if state is State.FAULT:
            self.get_logger().error(text)
        else:
            self.get_logger().info(text)
        self.state_heading = heading
        self.state.publish(String(data=state.value))
        if state is State.SLEEP:
            self.request_sleep.publish(Empty())
        elif state is State.DOCKED:
            self.clear_to_take_off.publish(Empty())


def main(args=None) -> None:
    run(MissionFsmNode, args)


if __name__ == '__main__':
    main()
