#!/usr/bin/env bash
# PX4 SITL + Gazebo Sim + ros_gz_bridge. Run inside the dev container; one Ctrl-C stops it all.
#   ./sim/launch.sh [--headless] [--world NAME|FILE.sdf] [--payload X,Y,YAW]... [--no-payload]
# Default world: walls. Each --payload adds one (payload_1, payload_2, ...) at that pose, in metres
# and radians. By default there is one, 0.6 m in front of the drone and facing its tag.
set -eo pipefail   # no -u: ROS setup.bash reads unset variables

SIM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEAM_WORLDS="$SIM_DIR/../gz_worlds"
PX4_DIR="${PX4_DIR:-$HOME/PX4-Autopilot}"
PX4_BUILD="$PX4_DIR/build/px4_sitl_default"
PX4_GZ="$PX4_DIR/Tools/simulation/gz"
HEADLESS=false
WORLD=walls
PAYLOADS=()
DEFAULT_PAYLOAD=0.6,0,3.1416

while [[ $# -gt 0 ]]; do
    case "$1" in
        --headless) HEADLESS=true ;;
        --world)    WORLD="${2:?--world needs a value}"; shift ;;
        --payload)
            [[ "${2:-}" =~ ^-?[0-9.]+,-?[0-9.]+,-?[0-9.]+$ ]] || { echo "--payload needs X,Y,YAW" >&2; exit 1; }
            PAYLOADS+=("$2"); shift ;;
        --no-payload) DEFAULT_PAYLOAD= ;;
        -h|--help)  sed -n '2,5p' "$0"; exit 0 ;;
        *)          sed -n '2,5p' "$0" >&2; exit 1 ;;
    esac
    shift
done

[[ ${#PAYLOADS[@]} -gt 0 || -z "$DEFAULT_PAYLOAD" ]] || PAYLOADS=("$DEFAULT_PAYLOAD")

case "$WORLD" in
    *.sdf) SDF="$WORLD" ;;
    *)     SDF="$TEAM_WORLDS/$WORLD.sdf"; [[ -f "$SDF" ]] || SDF="$PX4_GZ/worlds/$WORLD.sdf" ;;
esac
[[ -f "$SDF" ]] || { echo "World not found: $WORLD" >&2; exit 1; }
# PX4 finds the world by its <world name>, which can differ from the file name (aeac.sdf is "walls").
WORLD_NAME="$(grep -oPm1 '<world\s+name="\K[^"]+' "$SDF")"

[[ -x "$PX4_BUILD/bin/px4" ]] || make -C "$PX4_DIR" px4_sitl
# shellcheck disable=SC1091
source /opt/ros/jazzy/setup.bash

# PX4 reads <PX4_GZ_MODELS>/<model>/model.sdf, so generate the team's drone in that layout.
MODELS="$(mktemp -d /tmp/sim_models.XXXXXX)"
DRONE="$SIM_DIR/models/vtol_dock"
mkdir "$MODELS/vtol_dock"
xacro "$DRONE/model.sdf.xacro" dir:="$DRONE" >"$MODELS/vtol_dock/model.sdf"
# Its PX4 settings: PX4's own startup files (as links) plus the team's airframe.
cp -rs "$PX4_BUILD/etc" "$MODELS/etc"
cp "$DRONE/22000_gz_vtol_dock" "$MODELS/etc/init.d-posix/airframes/"

PAYLOAD_PKG="$SIM_DIR/../ros_ws/src/payload_description"
for i in "${!PAYLOADS[@]}"; do
    name="payload_$((i + 1))"
    # config:= is passed so this works before the workspace is built.
    xacro "$PAYLOAD_PKG/urdf/payload.urdf.xacro" name:="$name" \
        config:="$PAYLOAD_PKG/config/payload.yaml" >"$MODELS/$name.urdf"
    sed "s/NAME/$name/g" "$SIM_DIR/payload_bridge.yaml" >"$MODELS/$name.yaml"
done

# PX4 normally sets these itself, but only when it starts Gazebo, which it doesn't here.
export GZ_IP=127.0.0.1
export GZ_SIM_RESOURCE_PATH="$PX4_GZ/models:$PX4_GZ/worlds:$TEAM_WORLDS"
export GZ_SIM_SYSTEM_PLUGIN_PATH="$PX4_BUILD/src/modules/simulation/gz_plugins"
export GZ_SIM_SERVER_CONFIG_PATH="$PX4_DIR/src/modules/simulation/gz_bridge/server.config"

# Each process gets its own process group, so stop() also reaches any children it spawns.
set -m
PIDS=()
stop() {
    trap - INT TERM EXIT
    echo "Stopping simulation..."
    for pid in "${PIDS[@]}"; do kill -TERM -- "-$pid" 2>/dev/null || true; done
    for _ in {1..10}; do
        pgrep -g "$(IFS=,; echo "${PIDS[*]}")" >/dev/null || break
        sleep 1
    done
    for pid in "${PIDS[@]}"; do kill -KILL -- "-$pid" 2>/dev/null || true; done
    wait 2>/dev/null || true
    rm -rf "$MODELS"
}
trap 'stop; exit 130' INT TERM
trap stop EXIT

# --headless-rendering even with the GUI: camera sensors rendered through the display
# crash the server on macOS/XQuartz.
gz sim --verbose=1 -r -s --headless-rendering "$SDF" </dev/null &
GZ_PID=$!; PIDS+=("$GZ_PID")

if ! $HEADLESS; then
    # Its output goes to a file: on macOS it always crashes (XQuartz lacks OpenGL 3.3).
    gz sim -g >/tmp/gz_gui.log 2>&1 </dev/null &
    PIDS+=($!)
    echo "Gazebo GUI log: /tmp/gz_gui.log"
fi

# Standalone: PX4 spawns the drone into the running world instead of starting its own
# Gazebo, which `make px4_sitl` leaves orphaned on Ctrl-C. -d: no interactive shell.
env -C "$PX4_BUILD/rootfs" PX4_SYS_AUTOSTART=22000 PX4_SIM_MODEL=gz_vtol_dock PX4_GZ_STANDALONE=1 \
    PX4_GZ_WORLD="$WORLD_NAME" PX4_GZ_MODELS="$MODELS" \
    "$PX4_BUILD/bin/px4" -d "$MODELS/etc" </dev/null &
PX4_PID=$!; PIDS+=("$PX4_PID")

ros2 run ros_gz_bridge parameter_bridge --ros-args \
    -p config_file:="$SIM_DIR/bridge.yaml" -p use_sim_time:=true </dev/null &
PIDS+=($!)

for i in "${!PAYLOADS[@]}"; do
    name="payload_$((i + 1))"
    IFS=, read -r x y yaw <<<"${PAYLOADS[i]}"
    ros2 run ros_gz_sim create -file "$MODELS/$name.urdf" -name "$name" \
        -x "$x" -y "$y" -z 0.002 -Y "$yaw" </dev/null &
    PIDS+=($!)
    ros2 run ros_gz_bridge parameter_bridge --ros-args -r __ns:="/$name" \
        -p config_file:="$MODELS/$name.yaml" -p use_sim_time:=true </dev/null &
    PIDS+=($!)
    ros2 run robot_state_publisher robot_state_publisher "$MODELS/$name.urdf" --ros-args \
        -r __ns:="/$name" -r joint_states:=wheel_state -p frame_prefix:="$name/" \
        -p use_sim_time:=true </dev/null &
    PIDS+=($!)
done

# postStart.sh normally starts the agent already; a second one would fight over port 8888.
if ! pgrep -x MicroXRCEAgent >/dev/null; then
    MicroXRCEAgent udp4 -p 8888 >/dev/null </dev/null &
    PIDS+=($!)
fi
set +m   # groups are set; this just silences bash's "Terminated" job notices

wait -n "$GZ_PID" "$PX4_PID" || true
echo "Gazebo or PX4 exited."
