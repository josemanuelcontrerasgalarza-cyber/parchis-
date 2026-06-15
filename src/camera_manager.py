"""
Camera Manager - Handles webcam and IP camera sources.
"""
import cv2
import threading
import time
import logging

logger = logging.getLogger(__name__)


class CameraManager:
    def __init__(self):
        self._cap = None
        self._lock = threading.Lock()
        self._frame = None
        self._active = False
        self._thread = None

    def start(self, source=0) -> bool:
        """Open camera source (int ID or URL string for IP cameras)."""
        self.stop()

        cap = cv2.VideoCapture(source)
        if not cap.isOpened():
            logger.error(f"Cannot open camera source: {source}")
            return False

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_FPS, 30)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self._cap = cap
        self._active = True
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
        logger.info(f"Camera started: {source}")
        return True

    def _capture_loop(self):
        while self._active:
            if self._cap and self._cap.isOpened():
                ret, frame = self._cap.read()
                if ret:
                    with self._lock:
                        self._frame = frame
                else:
                    time.sleep(0.01)
            else:
                time.sleep(0.05)

    def get_frame(self):
        with self._lock:
            return self._frame.copy() if self._frame is not None else None

    def stop(self):
        self._active = False
        if self._thread:
            self._thread.join(timeout=1.0)
        if self._cap:
            self._cap.release()
            self._cap = None
        self._frame = None

    def is_active(self) -> bool:
        return self._active and self._cap is not None

    def get_resolution(self):
        if self._cap:
            w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            return w, h
        return 0, 0
