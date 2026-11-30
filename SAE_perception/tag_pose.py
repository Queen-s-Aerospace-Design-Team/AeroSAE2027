"""
AprilTag pose estimation: turns a tag36h11 detection into a position
(x, y, z in metres) and orientation (yaw, pitch, roll in degrees)
relative to the camera.

Works with OpenCV 4.6 (the QADT container) and newer, and with any camera.
Only the calibration changes between cameras:
  - With a calibration file:  --calib calibration.npz  (team format, from
    SAE_perception/calibration_test.py) or --calib calibration.json
  - Without one, it estimates the camera from the resolution and field of
    view across the longer side of the image (default 67 deg, the iPhone main
    1x camera). Distances are only approximate in this mode (a few percent).

Examples:
    python tag_pose.py                                  # live camera 0, estimated intrinsics
    python tag_pose.py --camera 1                       # a different camera number
    python tag_pose.py --camera http://192.168.1.50:8080/video   # phone stream URL
    python tag_pose.py --image test.jpg                 # a single saved photo
    python tag_pose.py --calib calibration.json         # use a real calibration

Camera frame (OpenCV convention):
    x = right, y = down, z = forward out of the camera.

Keys: q = quit, s = save a screenshot.
"""
import argparse
import json
import time

import cv2 as cv
import numpy as np


def load_intrinsics(calib_path, width, height, hfov_deg):
    """Return (camera matrix, distortion coefficients, description)."""
    if calib_path:
        if calib_path.endswith(".npz"):
            # format from calibration_test.py
            data = np.load(calib_path)
            K = np.array(data["mtx"], dtype=np.float64)
            dist = np.array(data["dist"], dtype=np.float64).ravel()
            cw, ch = ((int(data["image_size"][0]), int(data["image_size"][1]))
                      if "image_size" in data else (None, None))
        else:
            # format from calibrate.py
            with open(calib_path) as f:
                calib = json.load(f)
            K = np.array(calib["camera_matrix"], dtype=np.float64)
            dist = np.array(calib["dist_coeffs"], dtype=np.float64).ravel()
            cw, ch = calib.get("image_width"), calib.get("image_height")
        if (cw, ch) != (width, height):
            print(f"WARNING: calibration is for {cw}x{ch} but frames are "
                  f"{width}x{height}. Pose will be wrong until these match.")
        return K, dist, f"calibration file {calib_path}"

    # Estimated pinhole camera from the field of view, no distortion.
    # hfov is measured across the image's LONGER side, so portrait and
    # landscape photos from the same camera give the same result.
    long_side = max(width, height)
    fx = (long_side / 2) / np.tan(np.radians(hfov_deg / 2))
    K = np.array([[fx, 0, width / 2],
                  [0, fx, height / 2],
                  [0, 0, 1]], dtype=np.float64)
    dist = np.zeros(5)
    return K, dist, f"ESTIMATED intrinsics (FOV {hfov_deg} deg on long side) - approximate only"


def rotation_to_ypr(rvec):
    """Rotation vector -> (yaw, pitch, roll) in degrees.
    pitch = about camera x (tilt up/down), yaw = about y (turn left/right),
    roll = about z (spin in the image)."""
    R, _ = cv.Rodrigues(rvec)
    # Make an upright printed tag squarely facing the camera read (0, 0, 0):
    # the tag's z axis points out of its face, toward the camera (flip y, z)
    # official apriltag-imgs tags are rotated 180 deg relative to OpenCV's
    # corner order for the 36h11 dictionary (flip x, y)
    # Combined: flip x and z.
    R = R @ np.diag([-1.0, 1.0, -1.0])
    angles, *_ = cv.RQDecomp3x3(R)
    pitch, yaw, roll = angles
    return yaw, pitch, roll


def make_detector():
    """Return a function frame -> (corners, ids) that works on both
    OpenCV 4.6 and older (functional aruco API) and 4.7+ (ArucoDetector)."""
    dictionary = cv.aruco.getPredefinedDictionary(cv.aruco.DICT_APRILTAG_36h11)

    if hasattr(cv.aruco, "ArucoDetector"):            # OpenCV 4.7 and newer
        params = cv.aruco.DetectorParameters()
        params.cornerRefinementMethod = cv.aruco.CORNER_REFINE_SUBPIX
        detector = cv.aruco.ArucoDetector(dictionary, params)

        def detect(frame):
            corners, ids, _ = detector.detectMarkers(frame)
            return corners, ids
    else:                                              # OpenCV 4.6 and older
        params = cv.aruco.DetectorParameters_create()
        params.cornerRefinementMethod = cv.aruco.CORNER_REFINE_SUBPIX

        def detect(frame):
            corners, ids, _ = cv.aruco.detectMarkers(frame, dictionary,
                                                     parameters=params)
            return corners, ids
    return detect


def process_frame(frame, detect, obj_pts, K, dist, tag_size, verbose=True):
    """Detect tags, estimate pose, draw results. Returns a list of poses."""
    corners, ids = detect(frame)
    poses = []
    if ids is None:
        return poses

    cv.aruco.drawDetectedMarkers(frame, corners, ids)
    for c, tag_id in zip(corners, ids.flatten()):
        ok, rvec, tvec = cv.solvePnP(obj_pts, c[0], K, dist,
                                     flags=cv.SOLVEPNP_IPPE_SQUARE)
        if not ok:
            continue
        x, y, z = tvec.flatten()
        yaw, pitch, roll = rotation_to_ypr(rvec)
        dist_m = float(np.linalg.norm(tvec))
        poses.append(dict(id=int(tag_id), x=x, y=y, z=z, range=dist_m,
                          yaw=yaw, pitch=pitch, roll=roll))

        cv.drawFrameAxes(frame, K, dist, rvec, tvec, tag_size / 2)
        label = f"id{tag_id} z={z:.2f}m yaw={yaw:.0f} pitch={pitch:.0f} roll={roll:.0f}"
        corner = tuple(int(v) for v in c[0][0])
        cv.putText(frame, label, (corner[0], max(corner[1] - 10, 20)),
                   cv.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        if verbose:
            print(f"id {tag_id}: x={x:+.3f} y={y:+.3f} z={z:.3f} m "
                  f"(range {dist_m:.3f} m) | yaw={yaw:+.1f} pitch={pitch:+.1f} "
                  f"roll={roll:+.1f} deg")
    return poses


def main():
    p = argparse.ArgumentParser(description="AprilTag (tag36h11) pose estimation")
    p.add_argument("--camera", default="0", help="camera number or stream URL")
    p.add_argument("--image", help="run on one saved image instead of live video")
    p.add_argument("--calib", help="calibration file, .npz (team format) or .json (optional)")
    p.add_argument("--tag-size", type=float, default=0.120,
                   help="outer black square edge in metres (default 0.120)")
    p.add_argument("--hfov", type=float, default=67.0,
                   help="field of view across the image's longer side, in degrees "
                        "(iPhone 1x is about 67). Used only without --calib")
    p.add_argument("--width", type=int, default=1920, help="requested capture width")
    p.add_argument("--height", type=int, default=1080, help="requested capture height")
    args = p.parse_args()

    # Tag corners in 3D, in the order OpenCV's detector returns them:
    # top-left, top-right, bottom-right, bottom-left
    s = args.tag_size / 2
    obj_pts = np.array([[-s, s, 0], [s, s, 0], [s, -s, 0], [-s, -s, 0]],
                       dtype=np.float32)

    if not hasattr(cv, "aruco"):
        raise SystemExit("This OpenCV build has no aruco module. On Ubuntu, "
                         "install it with: sudo apt install python3-opencv")
    print(f"OpenCV {cv.__version__}")
    detector = make_detector()

    # Single image mode
    if args.image:
        frame = cv.imread(args.image)
        if frame is None:
            raise SystemExit(f"Could not read {args.image}")
        h, w = frame.shape[:2]
        K, dist, desc = load_intrinsics(args.calib, w, h, args.hfov)
        print(f"Using {desc}, image {w}x{h}, tag size {args.tag_size} m")
        poses = process_frame(frame, detector, obj_pts, K, dist, args.tag_size)
        if not poses:
            print("No tags found.")
        cv.imwrite("pose_result.png", frame)
        print("Saved annotated image to pose_result.png")
        return

    # Live mode
    src = int(args.camera) if args.camera.isdigit() else args.camera
    cap = cv.VideoCapture(src)
    cap.set(cv.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv.CAP_PROP_FRAME_HEIGHT, args.height)
    ok, frame = cap.read()
    if not ok:
        raise SystemExit(f"Could not open camera '{args.camera}'. "
                         "Try another number (0, 1, 2) or check the stream URL.")
    h, w = frame.shape[:2]
    K, dist, desc = load_intrinsics(args.calib, w, h, args.hfov)
    print(f"Using {desc}, frames {w}x{h}, tag size {args.tag_size} m")

    shot = 0
    last_print = 0.0
    while ok:
        t0 = time.perf_counter()
        verbose = (t0 - last_print) > 0.5   # print at most twice a second
        process_frame(frame, detector, obj_pts, K, dist, args.tag_size, verbose)
        if verbose:
            last_print = t0
        ms = (time.perf_counter() - t0) * 1000
        cv.putText(frame, f"detect+pose {ms:.1f} ms", (10, 30),
                   cv.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv.imshow("tag pose (q quit, s save)", frame)
        key = cv.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("s"):
            name = f"pose_screenshot_{shot}.png"
            cv.imwrite(name, frame)
            print("saved", name)
            shot += 1
        ok, frame = cap.read()

    cap.release()
    cv.destroyAllWindows()


if __name__ == "__main__":
    main()
