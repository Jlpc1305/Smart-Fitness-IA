# Artefactos de ML

## Modelo web con aumento sintético

`synthetic_aug_v1/` contiene el modelo integrado, sus métricas, el experimento
reproducible y una copia del Random Forest web de tres clases que se usaba antes.
El modelo activo está en `frontend/public/models/squat-random-forest.json`.

- Entrenamiento real: 63 poses de fotos + 38 poses de repeticiones de video.
- Tarea binaria: `good` / `bad`; `bad back` y `bad heel` se agrupan como `bad`.
- Aumento: 50 variantes por pose real (5,050 sintéticas; 5,151 filas al ajustar,
  contando las 101 poses reales). Se aplican espejado horizontal, rotación leve
  y ruido pequeño en landmarks. Solo se aumentan filas del split de entrenamiento.
- Salidas: modelo Joblib, JSON compatible con el cargador web, evaluación y
  manifiesto con hashes de entrada.

### Lectura prudente de los resultados

- Fotos de validación: 14/15 aciertos; balanced accuracy 90.0%.
- Fotos de prueba: 21/21 aciertos. Es una muestra pequeña y el split no está
  agrupado por persona; el resultado no demuestra generalización a personas nuevas.
- Videos reservados por participante: 18/27 aciertos (66.7%); balanced accuracy
  78.6%. En esta evaluación exploratoria el candidato igualó al modelo web y
  quedó por debajo del candidato mixto previo (19/27). Esta reserva ya se había
  consultado en la iteración anterior y no es una prueba nueva e intacta.

El modelo binario se integró por decisión del proyecto para su presentación
universitaria. En la prueba disponible no mejoró el resultado por video frente
al modelo anterior. El modelo activo ya no distingue entre Bad back y Bad heel;
la interfaz muestra `Good` o `Bad` y explica ese alcance. Las variantes
sintéticas son transformaciones de poses reales, no nuevas personas ni
evidencia adicional independiente.

Para restaurar el modelo anterior, copia
`previous_web_model_3class.json` a
`frontend/public/models/squat-random-forest.json`.

El script reproducible está en `ml/tools/synthetic_augmentation_experiment.py`.
Los videos fuente no se copian a este repositorio.
