from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    sim = ParameterValue(LaunchConfiguration('sim'), value_type=bool)
    name = LaunchConfiguration('name')
    config = PathJoinSubstitution(
        [FindPackageShare('payload_mission'), 'config', 'payload_mission.yaml'])

    def node(executable, **parameters):
        return Node(
            package='payload_mission',
            executable=executable,
            name=executable,
            namespace=name,
            output='screen',
            parameters=[config, {'use_sim_time': sim, **parameters}],
        )

    return LaunchDescription([
        DeclareLaunchArgument('sim', default_value='false', choices=['true', 'false'],
                              description='Run against sim/launch.sh instead of the real robot'),
        DeclareLaunchArgument(
            'name',
            default_value=PythonExpression(
                ["'payload_1' if '", LaunchConfiguration('sim'), "' == 'true' else ''"]),
            description='Topic prefix. Empty on the real robot'),
        DeclareLaunchArgument('search_turn', default_value='right', choices=['left', 'right'],
                              description='Payload 1 turns right to search, payload 2 left'),
        node('mission_fsm_node', search_turn=LaunchConfiguration('search_turn')),
        node('camera_node'),
        node('lidar_node'),
        node('line_following_node'),
        node('imu_node'),
        node('esp32_comms_node', simulated=sim),
    ])
