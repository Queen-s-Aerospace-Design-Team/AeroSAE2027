import cv2
import matplotlib.pyplot as plt
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
FILE_PATH = os.path.join(SCRIPT_DIR, "apriltags.png")

TAG_ID = 476  # Change to 0 for implementation - use this for the provided test image
print(cv2.__version__)

image = cv2.imread(FILE_PATH)

if image is None:
    raise ValueError("Image not loaded. Please check the image path.")

# Grayscale image
gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

# Dictionary storing all possible ids in the 36h11 family
aruco_dict = cv2.aruco.Dictionary_get(cv2.aruco.DICT_APRILTAG_36h11)

# Default dictionary parameters
parameters = cv2.aruco.DetectorParameters_create()

# Find all tags in the image and stores their corners in a list
corners, ids, rejected = cv2.aruco.detectMarkers(
    gray, aruco_dict, parameters=parameters
)

print("Detected markers:", ids)  # Test print statement --- remove in implementation


if ids is not None:

    # Search for implemented tag ID and use the corners as needed
    for i in range(len(ids)):
        if (ids[i] == TAG_ID):

            # TODO: do something with the list of corners
            print(f"corners of id {TAG_ID}:")
            print(corners[i])

    # Sketch tag border around tags in original image --- remove in implementation
    cv2.aruco.drawDetectedMarkers(image, corners, ids)
    plt.imshow(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
    plt.axis("off")
    plt.savefig(os.path.join(SCRIPT_DIR, "traced_img.png"), bbox_inches="tight")
    plt.show()
