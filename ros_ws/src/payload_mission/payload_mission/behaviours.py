"""
How the payload drives in each state.

Each function returns (forward speed in m/s, turn rate in rad/s, left positive). Those marked TODO
are the team's to write: they return a stop, so an unfinished behaviour can't move the robot.
"""

from dataclasses import dataclass
import math

from payload_mission.mission_fsm import State

STOP = (0.0, 0.0)


@dataclass
class Senses:
    """Everything a behaviour may steer by."""

    turn_sign: int = -1             # search turns: -1 right (payload 1), +1 left (payload 2)
    drive_off_speed: float = 0.05
    line_command: tuple = STOP      # what line_following_node wants to do
    heading: float = None           # rad, left positive. None if the gyro has gone quiet
    state_heading: float = None     # heading when this state began
    tag_visible: bool = False
    tag_position: tuple = (math.inf, math.inf, math.inf)  # camera frame: x right, y down, z ahead
    drone_distance: float = math.inf


def drive_off(senses):
    """Drive straight ahead until the state machine sees the line. An example to copy."""
    return senses.drive_off_speed, 0.0


def follow_line(senses):
    """Do what line_following_node asks."""
    return senses.line_command


def look_for_drone(senses):
    """
    Turn 90 degrees to face the middle of the zone, then hold still.

    TODO (#168): steer on heading - state_heading, in the direction of turn_sign. Turning back to
    the line afterwards also needs a home: either here or at the start of follow_line.
    """
    return STOP


def approach(senses):
    """
    Drive at the drone while lining up with the slit.

    TODO: use tag_position while the tag is visible, and drone_distance for range. The tag leaves
    the camera's view about 0.2 m from the drone.
    """
    return STOP


def insert(senses):
    """
    Push the rod into the slit without the camera.

    TODO: creep forward, straight, until the state machine sees the latch.
    """
    return STOP


BEHAVIOURS = {
    State.DRIVE_OFF: drive_off,
    State.FOLLOW_TO_NOTCH: follow_line,
    State.FOLLOW_AND_SEARCH: follow_line,
    State.LOOK_FOR_DRONE: look_for_drone,
    State.APPROACH: approach,
    State.INSERT: insert,
}


def command(state, senses):
    """Return the drive command for a state. States with no behaviour stop."""
    behaviour = BEHAVIOURS.get(state)
    return behaviour(senses) if behaviour else STOP
