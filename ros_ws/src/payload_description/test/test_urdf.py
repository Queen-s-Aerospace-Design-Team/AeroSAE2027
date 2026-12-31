"""Checks that catch a bad edit to config/payload.yaml before it reaches Gazebo."""

from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
import xacro
import yaml

PACKAGE = Path(__file__).parents[1]
CONFIG = PACKAGE / 'config' / 'payload.yaml'
MAX_DIMENSION = 0.3048  # SAE rules: 12 in, rod included


@pytest.fixture(scope='module')
def config():
    return yaml.safe_load(CONFIG.read_text())


@pytest.fixture(scope='module')
def robot():
    doc = xacro.process_file(str(PACKAGE / 'urdf' / 'payload.urdf.xacro'),
                             mappings={'name': 'payload_1', 'config': str(CONFIG)})
    return ET.fromstring(doc.toxml())


def vector(element):
    if element is None:
        return [0.0, 0.0, 0.0]
    return [float(v) for v in element.get('xyz', '0 0 0').split()]


def link_position(robot, link):
    """Position in base_footprint. Every parent of a solid link is unrotated, so just add."""
    position = [0.0, 0.0, 0.0]
    joints = {j.find('child').get('link'): j for j in robot.findall('joint')}
    while link in joints:
        joint = joints[link]
        position = [a + b for a, b in zip(position, vector(joint.find('origin')))]
        link = joint.find('parent').get('link')
    return position


def bounds(robot):
    """Return the (min, max) corners of all collision shapes in base_footprint."""
    low, high = [float('inf')] * 3, [float('-inf')] * 3
    for link in robot.findall('link'):
        for collision in link.findall('collision'):
            shape = collision.find('geometry')[0]
            if shape.tag == 'box':
                half = [float(v) / 2 for v in shape.get('size').split()]
            elif shape.tag == 'sphere':
                half = [float(shape.get('radius'))] * 3
            else:
                radius, length = float(shape.get('radius')), float(shape.get('length'))
                is_wheel = 'wheel' in link.get('name')
                half = [radius, length / 2, radius] if is_wheel else [radius, radius, length / 2]
            centre = [a + b for a, b in zip(link_position(robot, link.get('name')),
                                            vector(collision.find('origin')))]
            low = [min(a, c - h) for a, c, h in zip(low, centre, half)]
            high = [max(a, c + h) for a, c, h in zip(high, centre, half)]
    return low, high


def test_within_size_limit(robot):
    low, high = bounds(robot)
    assert max(b - a for a, b in zip(low, high)) <= MAX_DIMENSION


def test_wheels_and_caster_touch_the_ground(robot, config):
    low, _ = bounds(robot)
    assert low[2] == pytest.approx(0.0, abs=1e-6)
    caster = link_position(robot, 'caster_link')[2]
    ride_height = config['wheels']['diameter'] / 2 - config['motors']['axle'][2]
    assert ride_height > 0, 'wheels are too small: the plate would touch the ground'
    assert caster == pytest.approx(ride_height / 2)


def test_rod_reaches_its_height(robot, config):
    _, high = bounds(robot)
    assert high[2] == pytest.approx(config['rod']['top_height'])


def test_lidar_tops_the_rod_with_the_camera_below(robot, config):
    lidar = link_position(robot, 'lidar_link')[2]
    camera = link_position(robot, 'camera_link')[2]
    half_lidar = config['lidar']['size'][2] / 2
    assert lidar + half_lidar == pytest.approx(config['rod']['top_height'])
    assert camera + config['camera']['size'][2] / 2 <= lidar - half_lidar


def test_line_sensor_is_in_range(robot):
    assert 0 < link_position(robot, 'line_sensor_link')[2] <= 0.0095


def test_balanced_between_wheels_and_caster(robot):
    """The centre of mass must sit between the axle (x = 0) and the caster, or it tips."""
    total = moment = 0.0
    for link in robot.findall('link'):
        mass = link.find('inertial/mass')
        if mass is not None:
            total += float(mass.get('value'))
            moment += float(mass.get('value')) * link_position(robot, link.get('name'))[0]
    assert link_position(robot, 'caster_link')[0] < moment / total < 0


def test_topics_use_the_robot_name(robot):
    topics = [e.text for tag in ('topic', 'odom_topic', 'camera_info_topic')
              for e in robot.iter(tag)]
    assert topics
    assert all(topic.startswith('payload_1/') for topic in topics)
