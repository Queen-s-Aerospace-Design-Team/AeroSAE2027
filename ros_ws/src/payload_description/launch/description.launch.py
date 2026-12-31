from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import Command, LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    name = LaunchConfiguration('name')
    use_sim_time = LaunchConfiguration('use_sim_time')
    rviz = LaunchConfiguration('rviz')
    share = FindPackageShare('payload_description')
    xacro_file = PathJoinSubstitution([share, 'urdf', 'payload.urdf.xacro'])

    return LaunchDescription([
        DeclareLaunchArgument('name', default_value='payload',
                              description='Prefix for topics and TF frames'),
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='false',
                              description='Also open RViz, with the wheels held still'),
        Node(
            package='robot_state_publisher',
            executable='robot_state_publisher',
            namespace=name,
            output='screen',
            parameters=[{
                'robot_description': ParameterValue(
                    Command(['xacro ', xacro_file, ' name:=', name]), value_type=str),
                'frame_prefix': [name, '/'],
                'use_sim_time': use_sim_time,
            }],
        ),
        Node(
            package='joint_state_publisher',
            executable='joint_state_publisher',
            namespace=name,
            condition=IfCondition(rviz),
        ),
        Node(
            package='rviz2',
            executable='rviz2',
            namespace=name,
            arguments=['-d', PathJoinSubstitution([share, 'rviz', 'payload.rviz']),
                       '-f', [name, '/base_footprint']],
            condition=IfCondition(rviz),
        ),
    ])
