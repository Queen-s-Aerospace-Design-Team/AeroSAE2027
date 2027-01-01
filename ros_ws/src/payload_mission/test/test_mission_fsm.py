"""Every transition in the mission, with no ROS and no robot."""

from payload_mission.mission_fsm import Config, Inputs, MissionFsm, State
import pytest

CONFIG = Config()
SEES_TAG = {'tag_visible': True, 'tag_offset': 0.0}
LINED_UP = {**SEES_TAG, 'drone_distance': CONFIG.insert_range}
NOTHING = {}


def fsm_in(state, **attributes):
    """Return a state machine that has just entered a state, at time 0."""
    fsm = MissionFsm(CONFIG)
    fsm.state = state
    for name, value in attributes.items():
        setattr(fsm, name, value)
    return fsm


@pytest.mark.parametrize('start, inputs, after, expected', [
    (State.DOCKED, NOTHING, 1e6, State.DOCKED),
    (State.DOCKED, {'landed': True}, 1, State.DRIVE_OFF),
    (State.DOCKED, {'wake': True}, 1, State.WAKE_CHECK),
    (State.DOCKED, {'wake': True, 'latched': True}, 1, State.DOCKED),
    (State.DRIVE_OFF, NOTHING, 1, State.DRIVE_OFF),
    (State.DRIVE_OFF, {'line_detected': True}, 1, State.FOLLOW_TO_NOTCH),
    (State.DRIVE_OFF, NOTHING, CONFIG.drive_off_time + 1, State.FAULT),
    (State.FOLLOW_TO_NOTCH, {'line_detected': True}, 1, State.FOLLOW_TO_NOTCH),
    (State.FOLLOW_TO_NOTCH, {'on_notch': True}, 1, State.SLEEP),
    (State.FOLLOW_TO_NOTCH, NOTHING, CONFIG.follow_time + 1, State.FAULT),
    (State.SLEEP, NOTHING, 1e6, State.SLEEP),
    (State.SLEEP, {'landed': True}, 1, State.SLEEP),
    (State.SLEEP, {'wake': True}, 1, State.WAKE_CHECK),
    (State.WAKE_CHECK, {'on_notch': True}, 1, State.FOLLOW_AND_SEARCH),
    (State.WAKE_CHECK, NOTHING, CONFIG.wake_check_time + 1, State.FAULT),
    (State.FOLLOW_AND_SEARCH, {'travelled': CONFIG.search_spacing / 2}, 1,
     State.FOLLOW_AND_SEARCH),
    (State.FOLLOW_AND_SEARCH, {'travelled': CONFIG.search_spacing}, 1, State.LOOK_FOR_DRONE),
    # Only a search stop may find the drone: along the line, the lidar can see the other payload.
    (State.FOLLOW_AND_SEARCH, {'drone_distance': 0.5}, 1, State.FOLLOW_AND_SEARCH),
    (State.FOLLOW_AND_SEARCH, NOTHING, CONFIG.search_time + 1, State.FAULT),
    (State.LOOK_FOR_DRONE, SEES_TAG, 1, State.APPROACH),
    (State.LOOK_FOR_DRONE, {'drone_distance': CONFIG.detect_range}, 1, State.APPROACH),
    (State.LOOK_FOR_DRONE, {'drone_distance': CONFIG.detect_range + 0.1}, 1,
     State.LOOK_FOR_DRONE),
    (State.LOOK_FOR_DRONE, NOTHING, CONFIG.look_time + 1, State.FOLLOW_AND_SEARCH),
    (State.LOOK_FOR_DRONE, NOTHING, CONFIG.search_time + 1, State.FAULT),
    (State.APPROACH, SEES_TAG, 1, State.APPROACH),
    (State.APPROACH, LINED_UP, 1, State.INSERT),
    (State.APPROACH, {**LINED_UP, 'tag_offset': -0.02}, 1, State.APPROACH),
    (State.APPROACH, {**LINED_UP, 'tag_visible': False}, 1, State.APPROACH),
    (State.APPROACH, NOTHING, CONFIG.lost_time + 0.1, State.FOLLOW_AND_SEARCH),
    (State.APPROACH, SEES_TAG, CONFIG.approach_time + 1, State.FAULT),
    (State.INSERT, NOTHING, 1, State.INSERT),
    (State.INSERT, {'latched': True}, 1, State.DOCKED),
    (State.INSERT, NOTHING, CONFIG.insert_time + 1, State.APPROACH),
    (State.FAULT, {'landed': True, 'wake': True, 'latched': True}, 1e6, State.FAULT),
])
def test_transition(start, inputs, after, expected):
    assert fsm_in(start).update(Inputs(**inputs), after) is expected


@pytest.mark.parametrize('state', list(State))
def test_esp32_fault_stops_every_moving_state(state):
    resting = state in (State.DOCKED, State.SLEEP)
    expected = state if resting else State.FAULT
    assert fsm_in(state).update(Inputs(mcu_fault=True), 0.1) is expected


def test_gives_up_after_too_many_misses():
    fsm = fsm_in(State.APPROACH)
    now = 0.0
    for attempt in range(1, CONFIG.max_insert_tries + 1):
        assert fsm.update(Inputs(**LINED_UP), now) is State.INSERT
        now += CONFIG.insert_time + 1
        missed = fsm.update(Inputs(), now)
        assert missed is (State.APPROACH if attempt < CONFIG.max_insert_tries else State.FAULT)


def test_search_stops_are_evenly_spaced():
    """Each stop is measured from the last one, not from the start."""
    fsm = fsm_in(State.LOOK_FOR_DRONE)
    now = CONFIG.look_time + 1
    assert fsm.update(Inputs(travelled=1.0), now) is State.FOLLOW_AND_SEARCH
    assert fsm.update(Inputs(travelled=1.0), now + 1) is State.FOLLOW_AND_SEARCH
    assert fsm.update(Inputs(travelled=1.0 + CONFIG.search_spacing), now + 2) \
        is State.LOOK_FOR_DRONE


def test_search_time_starts_at_waking_up():
    """Hours asleep must not count as searching."""
    fsm = fsm_in(State.SLEEP)
    fsm.update(Inputs(wake=True), 10000)
    fsm.update(Inputs(on_notch=True), 10001)
    assert fsm.update(Inputs(), 10002) is State.FOLLOW_AND_SEARCH


def test_whole_mission():
    fsm = MissionFsm(CONFIG)
    steps = [
        ({'landed': True}, State.DRIVE_OFF),
        ({'line_detected': True}, State.FOLLOW_TO_NOTCH),
        ({'on_notch': True}, State.SLEEP),
        ({'wake': True}, State.WAKE_CHECK),
        ({'on_notch': True}, State.FOLLOW_AND_SEARCH),
        ({'travelled': 0.4}, State.LOOK_FOR_DRONE),
        ({**SEES_TAG, 'travelled': 0.4}, State.APPROACH),
        (LINED_UP, State.INSERT),
        ({'latched': True}, State.DOCKED),
        ({'landed': True}, State.DRIVE_OFF),
    ]
    for now, (inputs, expected) in enumerate(steps, 1):
        assert fsm.update(Inputs(**inputs), now) is expected
        assert fsm.reason
