"""
The payload's mission as a state machine.

There is no ROS here, so every transition can be tested without a robot. mission_fsm_node feeds it
sensor values and acts on the state it returns. How the payload drives in each state is in
behaviours.py.
"""

from dataclasses import dataclass
from enum import Enum
import math


class State(Enum):
    """Where the payload is in its mission. The wiki's Payload Overview has the diagram."""

    DOCKED = 'docked'                         # on the drone, or just booted
    DRIVE_OFF = 'drive_off'                   # leaving the drone, looking for the line
    FOLLOW_TO_NOTCH = 'follow_to_notch'       # following the line to a notch to rest on
    SLEEP = 'sleep'                           # waiting on the notch; the Pi's power is cut
    WAKE_CHECK = 'wake_check'                 # awake again: is it really on a notch?
    FOLLOW_AND_SEARCH = 'follow_and_search'   # following the line between search stops
    LOOK_FOR_DRONE = 'look_for_drone'         # stopped, turned 90 degrees, looking
    APPROACH = 'approach'                     # driving at the drone, lining up with the slit
    INSERT = 'insert'                         # the last stretch, rod going into the slit
    FAULT = 'fault'                           # stopped. Only a restart leaves this state


@dataclass
class Inputs:
    """What the payload knows right now. Distances in metres."""

    landed: bool = False            # radio: the drone carrying this payload has landed
    wake: bool = False              # radio: the drone is back for this payload
    line_detected: bool = False
    on_notch: bool = False
    tag_visible: bool = False
    tag_offset: float = math.inf    # sideways distance from the camera's centre to the tag
    drone_distance: float = math.inf  # nearest object the lidar sees
    travelled: float = 0.0          # running total from the wheel encoders
    latched: bool = False
    mcu_fault: bool = False


@dataclass
class Config:
    """Limits, loaded from config/payload_mission.yaml. Metres and seconds."""

    search_spacing: float = 0.3      # drive this far between search stops
    look_time: float = 5.0           # turn and look for this long at each stop
    detect_range: float = 1.5        # ignore lidar objects farther away than this
    lost_time: float = 1.0           # give up on the drone after losing it for this long
    insert_range: float = 0.25       # close enough to start inserting
    insert_tolerance: float = 0.005  # and lined up at least this well
    insert_time: float = 5.0         # no latch after this long counts as a miss
    max_insert_tries: int = 3
    wake_check_time: float = 5.0
    drive_off_time: float = 60.0
    follow_time: float = 120.0       # to the notch
    search_time: float = 180.0       # from waking up to finding the drone
    approach_time: float = 60.0


class MissionFsm:
    """Decides the next state. Call update() at a steady rate."""

    def __init__(self, config=None, now=0.0) -> None:
        self.config = config or Config()
        self.state = State.DOCKED
        self.reason = 'started'      # why it entered this state
        self.insert_tries = 0
        self._entered = now
        self._search_started = now
        self._last_seen = now
        self._last_stop = 0.0

    def update(self, inputs, now):
        """Move at most one state on, and return the state."""
        change = self._next(inputs, now)
        if change is not None:
            self._enter(*change, inputs, now)
        return self.state

    def _enter(self, state, reason, inputs, now):
        if state is State.FOLLOW_AND_SEARCH:
            self._last_stop = inputs.travelled
            if self.state is State.WAKE_CHECK:
                self._search_started = now
        elif state is State.APPROACH:
            self._last_seen = now
            if self.state is State.LOOK_FOR_DRONE:
                self.insert_tries = 0
        elif state is State.INSERT:
            self.insert_tries += 1
        self.state, self.reason, self._entered = state, reason, now

    def _sees_drone(self, inputs):
        return inputs.tag_visible or inputs.drone_distance <= self.config.detect_range

    def _next(self, inputs, now):
        """Return (new state, reason), or None to stay."""
        config, state, elapsed = self.config, self.state, now - self._entered

        if state is State.FAULT:
            return None
        if inputs.mcu_fault and state not in (State.DOCKED, State.SLEEP):
            return State.FAULT, 'the ESP32 reported a fault'

        if state is State.DOCKED:
            if inputs.landed:
                return State.DRIVE_OFF, 'the drone landed'
            # The Pi is off during sleep, so after waking it boots into DOCKED, not SLEEP.
            if inputs.wake and not inputs.latched:
                return State.WAKE_CHECK, 'woken after booting'

        elif state is State.DRIVE_OFF:
            if inputs.line_detected:
                return State.FOLLOW_TO_NOTCH, 'found the line'
            if elapsed > config.drive_off_time:
                return State.FAULT, 'never found the line'

        elif state is State.FOLLOW_TO_NOTCH:
            if inputs.on_notch:
                return State.SLEEP, 'reached the notch'
            if elapsed > config.follow_time:
                return State.FAULT, 'never reached a notch'

        elif state is State.SLEEP:
            if inputs.wake:
                return State.WAKE_CHECK, 'woken'

        elif state is State.WAKE_CHECK:
            if inputs.on_notch:
                return State.FOLLOW_AND_SEARCH, 'on the notch and ready'
            if elapsed > config.wake_check_time:
                return State.FAULT, 'woke up but is not on a notch'

        elif state in (State.FOLLOW_AND_SEARCH, State.LOOK_FOR_DRONE):
            looking = state is State.LOOK_FOR_DRONE
            if looking and self._sees_drone(inputs):
                return State.APPROACH, 'found the drone'
            if now - self._search_started > config.search_time:
                return State.FAULT, 'never found the drone'
            if looking and elapsed > config.look_time:
                return State.FOLLOW_AND_SEARCH, 'nothing here'
            if not looking and inputs.travelled - self._last_stop >= config.search_spacing:
                return State.LOOK_FOR_DRONE, 'search stop'

        elif state is State.APPROACH:
            if self._sees_drone(inputs):
                self._last_seen = now
            if (inputs.tag_visible and abs(inputs.tag_offset) <= config.insert_tolerance
                    and inputs.drone_distance <= config.insert_range):
                return State.INSERT, 'lined up and close'
            if now - self._last_seen > config.lost_time:
                return State.FOLLOW_AND_SEARCH, 'lost the drone'
            if elapsed > config.approach_time:
                return State.FAULT, 'could not line up'

        elif state is State.INSERT:
            if inputs.latched:
                return State.DOCKED, 'latched'
            if elapsed > config.insert_time:
                if self.insert_tries >= config.max_insert_tries:
                    return State.FAULT, 'missed the slit too many times'
                return State.APPROACH, 'missed the slit'

        return None
