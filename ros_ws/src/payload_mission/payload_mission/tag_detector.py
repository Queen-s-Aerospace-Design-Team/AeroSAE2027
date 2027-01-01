"""
AprilTag (36h11) detection and pose.

Adapted from SAE_perception/tag_pose.py by Hayden Leeder (branch perception/tag-pose-estimation),
which also has the live viewer and the yaw, pitch and roll maths.
"""

import cv2
import numpy as np


class TagDetector:
    """Finds one tag ID in an image and works out where it is."""

    def __init__(self, tag_id, tag_size) -> None:
        self.tag_id = tag_id
        half = tag_size / 2
        # The order OpenCV returns corners: top-left, top-right, bottom-right, bottom-left.
        self.corners = np.array(
            [[-half, half, 0], [half, half, 0], [half, -half, 0], [-half, -half, 0]],
            dtype=np.float32)

        dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
        if hasattr(cv2.aruco, 'ArucoDetector'):  # OpenCV 4.7 and newer
            parameters = cv2.aruco.DetectorParameters()
            parameters.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
            self._detect = cv2.aruco.ArucoDetector(dictionary, parameters).detectMarkers
        else:                                    # OpenCV 4.6, in the dev container
            parameters = cv2.aruco.DetectorParameters_create()
            parameters.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
            self._detect = lambda image: cv2.aruco.detectMarkers(
                image, dictionary, parameters=parameters)

    def find(self, gray, camera_matrix, distortion):
        """
        Return (position, rotation matrix) of the tag in the camera frame, or None.

        Position is in metres: x right, y down, z ahead.
        """
        corners, ids, _ = self._detect(gray)
        if ids is None or self.tag_id not in ids:
            return None
        found = corners[int(np.where(ids.flatten() == self.tag_id)[0][0])]
        ok, rotation, position = cv2.solvePnP(
            self.corners, found.reshape(4, 2), camera_matrix, distortion,
            flags=cv2.SOLVEPNP_IPPE_SQUARE)
        if not ok:
            return None
        return position.flatten(), cv2.Rodrigues(rotation)[0]
