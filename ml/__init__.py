"""Smart Fitness IA - infraestructura de ML (fase ML-01).

Este paquete es independiente del backend FastAPI y del frontend React. No
importa torch, sklearn ni mediapipe al cargarse: cada modulo lo hace de forma
perezosa para que el contrato de pose y sus pruebas funcionen con la biblioteca
estandar.
"""

__all__ = ["preprocessing", "datasets", "models", "training", "evaluation"]
