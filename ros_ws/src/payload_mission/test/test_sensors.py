"""The sensor maths, without ROS running."""

import math

import cv2
import numpy as np
from payload_mission import behaviours
from payload_mission.camera_node import quaternion
from payload_mission.lidar_node import nearest_ahead
from payload_mission.line_following_node import readings_from_strip
from payload_mission.line_logic import line_detected
from payload_mission.mission_fsm import State
from payload_mission.tag_detector import TagDetector
import pytest

CAMERA = np.array([[500.0, 0, 320], [0, 500.0, 240], [0, 0, 1]])


def tag_image(size_px):
    """Draw tag 0 in the middle of a white 640 x 480 image."""
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    draw = getattr(cv2.aruco, 'generateImageMarker', None) or cv2.aruco.drawMarker
    image = np.full((480, 640), 255, np.uint8)
    top, left = 240 - size_px // 2, 320 - size_px // 2
    image[top:top + size_px, left:left + size_px] = draw(dictionary, 0, size_px)
    return image


def test_tag_position():
    # 0.09 m across 100 pixels, with a focal length of 500 pixels, is 0.45 m away.
    position, _ = TagDetector(0, 0.09).find(tag_image(100), CAMERA, np.zeros(5))
    assert position == pytest.approx([0, 0, 0.45], abs=0.01)


def test_other_tags_are_ignored():
    assert TagDetector(5, 0.09).find(tag_image(100), CAMERA, np.zeros(5)) is None


def test_no_tag():
    blank = np.full((480, 640), 255, np.uint8)
    assert TagDetector(0, 0.09).find(blank, CAMERA, np.zeros(5)) is None


@pytest.mark.parametrize('vector', [(0, 0, 0), (0.5, -0.2, 0.1), (3.1, 0, 0), (0, 3.1, 0.2)])
def test_quaternion(vector):
    angle = np.linalg.norm(vector)
    expected = np.append(np.array(vector) * (np.sin(angle / 2) / angle if angle else 0),
                         np.cos(angle / 2))
    result = np.array(quaternion(cv2.Rodrigues(np.array(vector, dtype=float))[0]))
    assert abs(result @ expected) == pytest.approx(1)  # q and -q are the same rotation


def test_nearest_ahead_ignores_the_floor_the_wings_and_missing_zones():
    points = np.array([[0.2, 0, -0.07], [0.3, 0, 0.15], [0.9, 0.1, 0.0], [0.6, -0.1, 0.02],
                       [math.inf, 0, 0]])
    assert nearest_ahead(points, -0.026, 0.049) == pytest.approx(0.6)


def test_nearest_ahead_with_nothing_there():
    assert nearest_ahead(np.full((4, 3), math.inf), -0.026, 0.049) == math.inf


def test_strip_reads_left_to_right():
    strip = np.full((8, 80), 255, np.uint8)
    strip[:, :10] = 0
    readings = readings_from_strip(strip)
    assert readings == pytest.approx([1, 0, 0, 0, 0, 0, 0, 0])
    assert line_detected(readings, 0.5)
    assert not line_detected([0.1] * 8, 0.5)


@pytest.mark.parametrize('state', [State.DOCKED, State.SLEEP, State.WAKE_CHECK, State.FAULT])
def test_resting_states_stop(state):
    moving = behaviours.Senses(line_command=(0.1, 0.5), drive_off_speed=0.1)
    assert behaviours.command(state, moving) == behaviours.STOP
