import cv2
import os
import time

# Fast OpenCV webcam scanner.
# Detection is performed on a small frame for speed.
# The saved frame is the actual camera frame (not the resized detection frame).

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IMAGE_DIR = os.path.join(BASE_DIR, "captured_images")
os.makedirs(IMAGE_DIR, exist_ok=True)

cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

last_capture = 0
cooldown = 1.0

while True:
    ret, frame = cap.read()

    if not ret:
        print("Camera not working")
        break

    # Only the detection copy is resized.
    detection_frame = cv2.resize(frame, (480, 360))

    gray = cv2.cvtColor(detection_frame, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(blurred, 40, 120)

    contours, _ = cv2.findContours(
        edges,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    square_found = False

    for contour in contours:
        area = cv2.contourArea(contour)

        if area < 1000:
            continue

        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(
            contour,
            0.04 * perimeter,
            True
        )

        if len(approx) == 4 and cv2.isContourConvex(approx):
            x, y, w, h = cv2.boundingRect(approx)
            ratio = w / float(max(h, 1))

            if 0.85 <= ratio <= 1.15:
                square_found = True

                cv2.drawContours(
                    detection_frame,
                    [approx],
                    -1,
                    (0, 255, 0),
                    2
                )

                cv2.putText(
                    detection_frame,
                    "SQUARE DETECTED",
                    (x, max(20, y - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 0),
                    2
                )

                now = time.time()

                if now - last_capture >= cooldown:
                    filename = os.path.join(
                        IMAGE_DIR,
                        f"square_{int(now * 1000)}.jpg"
                    )

                    # IMPORTANT:
                    # Save the original 640x480 camera frame, not the
                    # resized/annotated detection frame.
                    cv2.imwrite(filename, frame)

                    print("Picture captured:", filename)
                    last_capture = now

                break

    if not square_found:
        cv2.putText(
            detection_frame,
            "Searching...",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 0, 255),
            2
        )

    cv2.imshow("Fast Square Detection", detection_frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
