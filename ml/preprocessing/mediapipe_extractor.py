"""Extraccion de landmarks con MediaPipe Pose Landmarker (Python).

Las importaciones son perezosas: el contrato y las pruebas del modulo funcionan
sin instalar mediapipe/opencv. Si faltan dependencias, el error indica el comando
de instalacion.

Version de referencia del frontend: MediaPipe Tasks Vision 0.10.35. La version de
Python puede ser distinta; los indices de los 33 landmarks son estables. Pequenas
diferencias numericas entre implementaciones son esperables y no rompen el
contrato de 99 valores.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional


class MediaPipeUnavailableError(RuntimeError):
    pass


def _import_mediapipe() -> Any:
    try:
        import mediapipe as mp  # type: ignore
    except ImportError as error:  # pragma: no cover - depende del entorno
        raise MediaPipeUnavailableError(
            "mediapipe no esta instalado. Instala las dependencias del modulo ML "
            "con: python -m pip install -r ml/requirements.txt"
        ) from error
    return mp


def _import_cv2() -> Any:
    try:
        import cv2  # type: ignore
    except ImportError as error:  # pragma: no cover - depende del entorno
        raise MediaPipeUnavailableError(
            "opencv-python-headless no esta instalado. Instala las dependencias "
            "del modulo ML con: python -m pip install -r ml/requirements.txt"
        ) from error
    return cv2


def resolve_default_model_path() -> Path:
    """Busca el modelo .task local del frontend si no se indica otra ruta."""

    override = os.environ.get("SMARTFIT_POSE_MODEL")
    if override:
        return Path(override).expanduser().resolve()

    repo_root = Path(__file__).resolve().parents[2]
    candidate = (
        repo_root
        / "frontend"
        / "public"
        / "mediapipe"
        / "models"
        / "pose_landmarker_lite.task"
    )
    return candidate


def create_landmarker(
    model_path: str | Path,
    *,
    running_mode: str = "IMAGE",
    delegate: str = "CPU",
    num_poses: int = 1,
    min_detection_confidence: float = 0.5,
    min_tracking_confidence: float = 0.5,
    min_presence_confidence: float = 0.5,
) -> Any:
    """Crea un ``PoseLandmarker`` para imagenes o video.

    ``running_mode`` acepta ``IMAGE`` o ``VIDEO``. El llamador debe cerrar el
    objeto (``landmarker.close()``); ``PoseExtractor`` lo hace por ti.
    """

    mp = _import_mediapipe()
    model = Path(model_path)
    if not model.is_file():
        raise FileNotFoundError(
            f"No existe el modelo de pose en {model}. Descarga pose_landmarker_lite.task "
            "o pasa --model con una ruta valida."
        )

    from mediapipe.tasks import python as mp_python  # type: ignore
    from mediapipe.tasks.python import vision  # type: ignore

    mode_name = running_mode.upper()
    if mode_name not in ("IMAGE", "VIDEO"):
        raise ValueError("running_mode debe ser 'IMAGE' o 'VIDEO'.")
    mode = vision.RunningMode.IMAGE if mode_name == "IMAGE" else vision.RunningMode.VIDEO

    delegate_name = delegate.upper()
    delegate_value = (
        mp_python.BaseOptions.Delegate.GPU
        if delegate_name == "GPU"
        else mp_python.BaseOptions.Delegate.CPU
    )

    options = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(
            model_asset_path=str(model), delegate=delegate_value
        ),
        running_mode=mode,
        num_poses=num_poses,
        min_pose_detection_confidence=min_detection_confidence,
        min_pose_presence_confidence=min_presence_confidence,
        min_tracking_confidence=min_tracking_confidence,
        output_segmentation_masks=False,
    )
    return vision.PoseLandmarker.create_from_options(options)


def detect_image(landmarker: Any, image_path: str | Path) -> Any:
    """Ejecuta el landmarker sobre una imagen y devuelve el resultado crudo."""

    mp = _import_mediapipe()
    image = mp.Image.create_from_file(str(image_path))
    return landmarker.detect(image)


def detect_video_frame(landmarker: Any, frame_bgr: Any, timestamp_ms: int) -> Any:
    """Ejecuta el landmarker sobre un frame BGR de OpenCV."""

    mp = _import_mediapipe()
    cv2 = _import_cv2()
    frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
    return landmarker.detect_for_video(image, int(timestamp_ms))


class PoseExtractor:
    """Context manager que crea y cierra un ``PoseLandmarker``."""

    def __init__(
        self,
        model_path: str | Path | None = None,
        *,
        running_mode: str = "IMAGE",
        delegate: str = "CPU",
        num_poses: int = 1,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        resolved = Path(model_path) if model_path else resolve_default_model_path()
        self.model_path = resolved
        self.running_mode = running_mode.upper()
        self.delegate = delegate
        self.num_poses = num_poses
        self.min_detection_confidence = min_detection_confidence
        self.min_tracking_confidence = min_tracking_confidence
        self._landmarker: Optional[Any] = None

    def __enter__(self) -> "PoseExtractor":
        self._landmarker = create_landmarker(
            self.model_path,
            running_mode=self.running_mode,
            delegate=self.delegate,
            num_poses=self.num_poses,
            min_detection_confidence=self.min_detection_confidence,
            min_tracking_confidence=self.min_tracking_confidence,
        )
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        if self._landmarker is not None:
            self._landmarker.close()
            self._landmarker = None

    @property
    def landmarker(self) -> Any:
        if self._landmarker is None:
            raise RuntimeError("PoseExtractor debe usarse dentro de un bloque 'with'.")
        return self._landmarker

    def image(self, image_path: str | Path) -> Any:
        return detect_image(self.landmarker, image_path)

    def video_frame(self, frame_bgr: Any, timestamp_ms: int) -> Any:
        return detect_video_frame(self.landmarker, frame_bgr, timestamp_ms)


def read_video_frames(
    video_path: str | Path,
    *,
    stride: int = 15,
    max_frames: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Lee frames espaciados de un video.

    Devuelve una lista de ``{frame_index, timestamp_ms, frame_bgr}``. El stride
    reduce el coste; no se guarda video ni audio.
    """

    cv2 = _import_cv2()
    if stride < 1:
        raise ValueError("stride debe ser >= 1.")

    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise ValueError(f"No se pudo abrir el video: {video_path}")

    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    frames: List[Dict[str, Any]] = []
    index = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if index % stride == 0:
                timestamp_ms = int(round(index * 1000.0 / fps))
                frames.append(
                    {
                        "frame_index": index,
                        "timestamp_ms": timestamp_ms,
                        "frame_bgr": frame,
                    }
                )
                if max_frames is not None and len(frames) >= max_frames:
                    break
            index += 1
    finally:
        capture.release()
    return frames
