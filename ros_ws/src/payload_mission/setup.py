from glob import glob
import os

from setuptools import find_packages, setup

package_name = 'payload_mission'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='qadt',
    maintainer_email='qadt@todo.todo',
    description="The payload's mission: state machine, sensor nodes and the link to the ESP32",
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'camera_node = payload_mission.camera_node:main',
            'esp32_comms_node = payload_mission.esp32_comms_node:main',
            'imu_node = payload_mission.imu_node:main',
            'lidar_node = payload_mission.lidar_node:main',
            'line_following_node = payload_mission.line_following_node:main',
            'mission_fsm_node = payload_mission.mission_fsm_node:main',
        ],
    },
)
