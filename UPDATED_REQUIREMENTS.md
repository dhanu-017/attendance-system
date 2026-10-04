# ID Fast Scanner - Updated Requirements

## Scanner behavior
- Clicking **Open Camera** starts the camera immediately.
- There is no **Scan ID** button.
- The scanner continuously looks for a large card-shaped quadrilateral.
- After the shape is stable for several frames, it captures automatically.
- The image used for detection is only a temporary detection canvas.
- The image sent to the server is NOT the resized detection image.
- The browser uses `ImageCapture.takePhoto()` when available, sending the camera photo Blob directly.
- No crop, resize, or image-quality reduction is applied to that capture.
- The Flask endpoint keeps the image in memory and sends it directly to OpenRouter.
- The captured image is not saved as a file.
- After a successful scan, the scanner waits for the card to leave the frame before accepting the next scan.

## Event date
- Event creation now uses `<input type="date">`.
- The Flask backend accepts the browser's `YYYY-MM-DD` value.

## Browser note
The automatic rectangle detector uses OpenCV.js from the official OpenCV documentation CDN. Camera access still requires localhost/HTTPS and browser permission.


## Fast square detection update

The scanner detection now follows the supplied OpenCV logic:
- detection frame is 480x360
- grayscale + 3x3 Gaussian blur
- Canny edges 40/120
- `RETR_EXTERNAL` contours
- contour area >= 1000
- `approxPolyDP(..., 0.04 * perimeter)`
- exactly 4 convex points
- aspect ratio 0.85–1.15
- 1 second capture cooldown
- detection runs at approximately 30 FPS in the browser

The detection copy is never sent to OpenRouter. The browser capture uses the original camera photo, and the Python fallback saves the original camera frame rather than the resized detection frame.


## Detection fix (latest)
- Browser detector now follows the supplied OpenCV pipeline more closely.
- Detects square-like objects plus normal ID-card rectangles in landscape or portrait orientation.
- Uses 480x360 detection frames only; the submitted camera capture remains unfiltered.
- Capture starts after the first valid quadrilateral detection instead of waiting for multiple frames.
