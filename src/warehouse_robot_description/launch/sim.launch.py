import os
import tempfile
from pathlib import Path

import xacro
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, SetEnvironmentVariable, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


SPAWN_Z = '0.05'


def generate_launch_description():
    pkg_share = Path(get_package_share_directory('warehouse_robot_description'))
    gazebo_ros_share = Path(get_package_share_directory('gazebo_ros'))
    xacro_file = pkg_share / 'urdf' / 'ware.xacro'

    # --- Robot Description ---
    robot_description_config = xacro.process_file(str(xacro_file))
    robot_xml = robot_description_config.toxml()
    robot_description = {'robot_description': robot_xml}

    temp_urdf = Path(tempfile.gettempdir()) / 'ware_sim_launch_robot.urdf'
    temp_urdf.write_text(robot_xml)

    # --- Gazebo Paths ---
    gazebo_model_root = str(pkg_share.parent)
    existing_model_path = os.environ.get('GAZEBO_MODEL_PATH', '')

    gazebo_model_path = os.pathsep.join([
        gazebo_model_root,
        existing_model_path,
        '/usr/share/gazebo-11/models'
    ])

    gazebo_resource_path = os.pathsep.join([
        str(pkg_share),
        '/usr/share/gazebo-11'
    ])

    # --- World ---
    world_file = str(pkg_share / 'worlds' / 'warehouse.world')

    gui = LaunchConfiguration('gui')
    verbose = LaunchConfiguration('verbose')

    # --- PointCloud → LaserScan ---
    pointcloud_to_scan = Node(
        package='pointcloud_to_laserscan',
        executable='pointcloud_to_laserscan_node',
        name='pointcloud_to_laserscan',
        output='screen',
        parameters=[{
            'use_sim_time': True,
            'target_frame': 'base_link',
            'transform_tolerance': 0.01,
            'min_height': -10.0,
            'max_height': 10.0,
            'angle_min': -3.14,
            'angle_max': 3.14,
            'angle_increment': 0.01,
            'scan_time': 0.1,
            'range_min': 0.3,
            'range_max': 20.0,
        }],
        remappings=[
            ('cloud_in', '/velodyne_points'),
            ('scan', '/scan'),
        ]
    )

    return LaunchDescription([

        # --- Arguments ---
        DeclareLaunchArgument('gui', default_value='true'),
        DeclareLaunchArgument('verbose', default_value='false'),

        # --- Environment Fix ---
        SetEnvironmentVariable('GAZEBO_MODEL_PATH', gazebo_model_path),
        SetEnvironmentVariable('GAZEBO_RESOURCE_PATH', gazebo_resource_path),
        SetEnvironmentVariable('GAZEBO_MODEL_DATABASE_URI', ''),

        # --- Gazebo ---
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                str(gazebo_ros_share / 'launch' / 'gazebo.launch.py')
            ),
            launch_arguments={
                'world': world_file,
                'gui': gui,
                'verbose': verbose,
            }.items(),
        ),

        # --- Robot State Publisher ---
        Node(
            package='robot_state_publisher',
            executable='robot_state_publisher',
            name='robot_state_publisher',
            output='screen',
            parameters=[
                robot_description,
                {'use_sim_time': True}
            ],
        ),

        # --- ROS2 CONTROL NODE (CRITICAL) ---
        Node(
            package="controller_manager",
            executable="ros2_control_node",
            parameters=[
                robot_description,
                str(pkg_share / "config/controllers.yaml")
            ],
            output="screen",
        ),

        # --- PointCloud Conversion ---
        pointcloud_to_scan,

        # --- Spawn Robot ---
        TimerAction(
            period=5.0,
            actions=[
                Node(
                    package='gazebo_ros',
                    executable='spawn_entity.py',
                    arguments=[
                        '-file', str(temp_urdf),
                        '-entity', 'warehouse_robot',
                        '-timeout', '120',
                        '-x', '0.0',
                        '-y', '0.0',
                        '-z', SPAWN_Z,
                        '-Y', '0.0',
                    ],
                    output='screen',
                )
            ],
        ),

        # --- CONTROLLER SPAWNERS ---
        TimerAction(
            period=8.0,
            actions=[
                Node(
                    package="controller_manager",
                    executable="spawner",
                    arguments=["joint_state_broadcaster"],
                    output="screen",
                ),

                Node(
                    package="controller_manager",
                    executable="spawner",
                    arguments=["diff_drive_controller"],
                    output="screen",
                ),
            ],
        ),

    ])