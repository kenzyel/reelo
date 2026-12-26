from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Literal

import cv2
from pydantic import BaseModel, Field

CROP_RATIO_MIN = 0.15
CROP_RATIO_MAX = 0.85
SPLIT_MIN_SEPARATION_RATIO = 0.25
EMA_ALPHA = 0.35

ReframeMode = Literal["single", "split_screen", "center"]
FaceBox = tuple[float, float, float, float]


class ReframeKeyframe(BaseModel):
    time_sec: float
    mode: ReframeMode
    crop_x_ratio: float
    secondary_crop_x_ratio: float | None = None


class FaceBoxKeyframe(BaseModel):
    time_sec: float
    x: float
    y: float
    w: float
    h: float


class ReframePlan(BaseModel):
    source_width: int
    source_height: int
    dominant_mode: ReframeMode
    crop_x_ratio: float
    secondary_crop_x_ratio: float | None = None
    keyframes: list[ReframeKeyframe]
    face_boxes: list[FaceBoxKeyframe] = Field(default_factory=list)


def _clamp_unit(value: float) -> float:
    return round(max(0.0, min(1.0, float(value))), 4)


def _clamp_crop_ratio(ratio: float) -> float:
    return round(max(CROP_RATIO_MIN, min(CROP_RATIO_MAX, float(ratio))), 4)


def _face_area(face: FaceBox) -> float:
    return max(0.0, float(face[2])) * max(0.0, float(face[3]))


def _face_center_x_ratio(face: FaceBox, source_width: int) -> float:
    x, _y, w, _h = face
    return (float(x) + float(w) / 2.0) / float(source_width)


def _apply_ema(prev: float | None, target: float) -> float:
    if prev is None:
        return target
    return EMA_ALPHA * target + (1.0 - EMA_ALPHA) * prev


def compute_reframe_from_faces(
    frame_faces: list[tuple[float, list[FaceBox]]],
    source_width: int,
    source_height: int,
) -> ReframePlan:
    """Compute a deterministic 9:16 reframe plan from per-frame face boxes."""
    if source_width <= 0 or source_height <= 0:
        raise ValueError("source_width and source_height must be positive integers.")

    keyframes: list[ReframeKeyframe] = []
    face_boxes: list[FaceBoxKeyframe] = []
    ema_single: float | None = None
    ema_split_left: float | None = None
    ema_split_right: float | None = None
    ema_box_x: float | None = None
    ema_box_y: float | None = None
    ema_box_w: float | None = None
    ema_box_h: float | None = None

    for time_sec, faces in frame_faces:
        t = round(float(time_sec), 3)
        valid_faces = [f for f in faces if float(f[2]) > 0.0 and float(f[3]) > 0.0]

        if not valid_faces:
            keyframes.append(
                ReframeKeyframe(
                    time_sec=t,
                    mode="center",
                    crop_x_ratio=0.5,
                    secondary_crop_x_ratio=None,
                )
            )
            continue

        primary_face = max(valid_faces, key=_face_area)
        raw_x = _clamp_unit(float(primary_face[0]) / float(source_width))
        raw_y = _clamp_unit(float(primary_face[1]) / float(source_height))
        raw_w = _clamp_unit(float(primary_face[2]) / float(source_width))
        raw_h = _clamp_unit(float(primary_face[3]) / float(source_height))
        ema_box_x = _apply_ema(ema_box_x, raw_x)
        ema_box_y = _apply_ema(ema_box_y, raw_y)
        ema_box_w = _apply_ema(ema_box_w, raw_w)
        ema_box_h = _apply_ema(ema_box_h, raw_h)
        face_boxes.append(
            FaceBoxKeyframe(
                time_sec=t,
                x=_clamp_unit(ema_box_x),
                y=_clamp_unit(ema_box_y),
                w=_clamp_unit(ema_box_w),
                h=_clamp_unit(ema_box_h),
            )
        )

        if len(valid_faces) >= 2:
            top_two = sorted(valid_faces, key=_face_area, reverse=True)[:2]
            left_face, right_face = sorted(
                top_two,
                key=lambda f: _face_center_x_ratio(f, source_width),
            )
            left_raw = _face_center_x_ratio(left_face, source_width)
            right_raw = _face_center_x_ratio(right_face, source_width)

            if abs(right_raw - left_raw) >= SPLIT_MIN_SEPARATION_RATIO:
                ema_split_left = _apply_ema(ema_split_left, _clamp_crop_ratio(left_raw))
                ema_split_right = _apply_ema(ema_split_right, _clamp_crop_ratio(right_raw))
                keyframes.append(
                    ReframeKeyframe(
                        time_sec=t,
                        mode="split_screen",
                        crop_x_ratio=_clamp_crop_ratio(ema_split_left),
                        secondary_crop_x_ratio=_clamp_crop_ratio(ema_split_right),
                    )
                )
                continue

        target_ratio = _clamp_crop_ratio(_face_center_x_ratio(primary_face, source_width))
        ema_single = _apply_ema(ema_single, target_ratio)
        keyframes.append(
            ReframeKeyframe(
                time_sec=t,
                mode="single",
                crop_x_ratio=_clamp_crop_ratio(ema_single),
                secondary_crop_x_ratio=None,
            )
        )

    if not keyframes:
        return ReframePlan(
            source_width=source_width,
            source_height=source_height,
            dominant_mode="center",
            crop_x_ratio=0.5,
            secondary_crop_x_ratio=None,
            keyframes=[],
            face_boxes=[],
        )

    counts = Counter(kf.mode for kf in keyframes)
    mode_priority: dict[ReframeMode, int] = {"split_screen": 0, "single": 1, "center": 2}
    dominant_mode = min(counts.keys(), key=lambda m: (-counts[m], mode_priority[m]))
    dom_keyframes = [kf for kf in keyframes if kf.mode == dominant_mode]

    if dominant_mode == "center":
        summary_crop = 0.5
        summary_secondary: float | None = None
    elif dominant_mode == "single":
        summary_crop = _clamp_crop_ratio(float(median(kf.crop_x_ratio for kf in dom_keyframes)))
        summary_secondary = None
    else:
        summary_crop = _clamp_crop_ratio(float(median(kf.crop_x_ratio for kf in dom_keyframes)))
        sec_values = [
            kf.secondary_crop_x_ratio
            for kf in dom_keyframes
            if kf.secondary_crop_x_ratio is not None
        ]
        summary_secondary = (
            _clamp_crop_ratio(float(median(sec_values))) if sec_values else None
        )

    return ReframePlan(
        source_width=source_width,
        source_height=source_height,
        dominant_mode=dominant_mode,
        crop_x_ratio=summary_crop,
        secondary_crop_x_ratio=summary_secondary,
        keyframes=keyframes,
        face_boxes=face_boxes,
    )


def analyze_video_reframe(media_path: Path, sample_fps: float = 2.0) -> ReframePlan:
    """Sample frames from a local video file and compute an active-speaker reframe plan."""
    target = Path(media_path)
    if not target.exists():
        raise FileNotFoundError(f"Media file not found: {target}")
    if sample_fps <= 0.0:
        raise ValueError("sample_fps must be positive.")

    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    face_cascade = cv2.CascadeClassifier(str(cascade_path))
    if face_cascade.empty():
        raise RuntimeError(f"Failed to load OpenCV Haar cascade at {cascade_path}")

    cap = cv2.VideoCapture(str(target))
    frame_faces: list[tuple[float, list[FaceBox]]] = []
    width = 0
    height = 0
    try:
        if not cap.isOpened():
            raise RuntimeError(f"Failed to open video file: {target}")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if not math.isfinite(fps) or fps <= 0.0:
            fps = 30.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        if width <= 0 or height <= 0:
            raise RuntimeError(f"Invalid video dimensions ({width}x{height}) for {target}")

        frame_interval = max(1, int(round(fps / sample_fps)))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        def _detect_faces(frame: cv2.typing.MatLike) -> list[FaceBox]:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            detected = face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=(30, 30),
            )
            return (
                [(float(x), float(y), float(w), float(h)) for (x, y, w, h) in detected]
                if len(detected) > 0
                else []
            )

        used_seek = False
        if total_frames > 0:
            used_seek = True
            for target_frame in range(0, total_frames, frame_interval):
                if target_frame > 0:
                    if not cap.set(cv2.CAP_PROP_POS_FRAMES, float(target_frame)):
                        used_seek = False
                        break
                ret, frame = cap.read()
                if not ret:
                    if target_frame == 0:
                        used_seek = False
                    break
                frame_faces.append((round(target_frame / fps, 3), _detect_faces(frame)))

        if not used_seek:
            frame_faces.clear()
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0.0)
            frame_idx = 0
            while True:
                ret, frame = cap.read()
                if not ret:
                    break
                if frame_idx % frame_interval == 0:
                    frame_faces.append((round(frame_idx / fps, 3), _detect_faces(frame)))
                frame_idx += 1
    finally:
        cap.release()

    return compute_reframe_from_faces(
        frame_faces,
        source_width=width,
        source_height=height,
    )
