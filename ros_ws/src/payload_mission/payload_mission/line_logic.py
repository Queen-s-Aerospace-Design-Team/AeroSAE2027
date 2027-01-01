"""
Line following maths, with no ROS so it can be tested on a laptop and reused.

Readings are 8 numbers, robot's left to right: 0 is white floor, 1 is black line. Functions marked
TODO are the Line-following team's to write.
"""


def line_detected(readings, threshold):
    """Return True if any sensor is over the line."""
    return max(readings) >= threshold


def line_position(readings):
    """
    Return where the line is: -1 fully left, 0 centred, +1 fully right. None if not seen.

    TODO (#135): a weighted average of the readings.
    """
    return None


def on_notch(readings):
    """
    Return True when the payload is on a notch.

    TODO: agree what a notch looks like to the sensor. In the simulated zone it is a line that
    ends, so this will need some memory of what came before.
    """
    return False


def steering(position):
    """
    Return (forward speed in m/s, turn rate in rad/s, left positive) to stay on the line.

    TODO (#135): start with a turn rate proportional to position. Also handle the square's 90
    degree corners, and position None (line lost).
    """
    return 0.0, 0.0
