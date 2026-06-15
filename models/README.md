# Modelo YOLO para detección de piezas (opcional)

Chess Vision AI funciona sin este modelo usando visión clásica (OpenCV).
Si quieres mayor precisión en la detección, descarga un modelo YOLOv8 entrenado
con piezas de ajedrez.

## Opción recomendada: Roboflow Chess Pieces

1. Ve a: https://universe.roboflow.com/chess-project/chess-pieces-detector
2. Descarga el modelo en formato **YOLOv8 PyTorch** (.pt)
3. Renómbralo a `chess_pieces.pt`
4. Colócalo en esta carpeta (`models/chess_pieces.pt`)
5. Instala ultralytics: `pip install ultralytics`

La aplicación detectará el modelo automáticamente al iniciar.

## Clases del modelo

El modelo debe usar estas IDs de clase (o ajusta `YOLO_CLASS_MAP` en `config.py`):

| ID | Pieza       |
|----|-------------|
|  0 | Alfil negro |
|  1 | Rey negro   |
|  2 | Caballo neg |
|  3 | Peón negro  |
|  4 | Dama negra  |
|  5 | Torre negra |
|  6 | Alfil blanco|
|  7 | Rey blanco  |
|  8 | Caballo bl  |
|  9 | Peón blanco |
| 10 | Dama blanca |
| 11 | Torre blanca|

## Sin YOLO

Sin modelo, la aplicación usa detección clásica con OpenCV:
- Detecta presencia/ausencia de piezas por contraste de color
- Clasifica el tipo por altura y perfil de silueta
- Usa botón "Corregir posición" para errores de clasificación
