# Chess Vision AI

Aplicación de visión artificial que observa un tablero de ajedrez físico a través de la cámara y juega contra ti usando el motor Stockfish.

## Características

- **Detección automática** del tablero con OpenCV (perspectiva, iluminación variable)
- **Reconocimiento de piezas** por visión clásica + YOLO opcional
- **Conversión automática** a formato FEN
- **Análisis Stockfish 16** con profundidad configurable
- **Interfaz web moderna** — funciona en cualquier navegador
- **Instrucciones en español** — "Mueve el Caballo de g8 a f6"
- **Historial de partida** con reproducción de posiciones
- **Editor de posición** para corregir errores de detección
- **Soporte de cámara IP** (IP Webcam para Android)
- **>30 FPS** con webcams normales

## Instalación Rápida

### Linux / macOS
```bash
git clone <repo>
cd chess-vision-ai
chmod +x install.sh && ./install.sh
source .venv/bin/activate
python app.py
```

### Windows
```bat
git clone <repo>
cd chess-vision-ai
install.bat
.venv\Scripts\activate
python app.py
```

Abre el navegador en: **http://localhost:5000**

## Requisitos

| Componente | Requerimiento |
|------------|---------------|
| Python     | ≥ 3.9         |
| Stockfish  | 14+ (incluido en apt/brew) |
| Cámara     | Webcam, cámara IP, o teléfono |
| RAM        | 512 MB mínimo |

## Instalación manual

```bash
# Crear entorno virtual
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Instalar paquetes
pip install flask flask-socketio eventlet
pip install opencv-python numpy Pillow
pip install chess==1.9.4
pip install pyttsx3      # (opcional, para voz)

# Stockfish
sudo apt install stockfish        # Linux Debian/Ubuntu
brew install stockfish            # macOS
# Windows: descarga desde https://stockfishchess.org/download/

# Ejecutar
python app.py
```

## Cámara IP (teléfono como cámara)

1. Instala **IP Webcam** en Android (Play Store, gratis)
2. Abre la app y pulsa "Iniciar servidor"
3. Anota la URL que muestra (ej: `http://192.168.1.100:8080`)
4. En la app web, en el campo "Fuente de cámara" escribe:
   `http://192.168.1.100:8080/video`

## Modo de uso

1. **Inicia la cámara** → apunta al tablero
2. La IA detecta el tablero automáticamente (contorno verde)
3. **Coloca las piezas** en posición inicial o usa "Cargar FEN"
4. **Pulsa "Nueva Partida"** para inicializar
5. **Mueve una pieza** → la IA detecta el movimiento
6. **Lee la recomendación** en el panel central
7. Si la detección falla: **"Corregir posición"** → editor visual

## Detección de tablero

El algoritmo de detección:
1. Mejora contraste con CLAHE
2. Detecta bordes con Canny adaptativo
3. Encuentra el cuadrilátero más grande
4. Aplica transformación de perspectiva → imagen 800×800
5. Valida el patrón ajedrezado
6. Suaviza la posición a lo largo del tiempo

## YOLO (detección avanzada, opcional)

Para mejor reconocimiento de piezas:
```bash
pip install ultralytics
# Descarga el modelo y colócalo en:
# models/chess_pieces.pt
```
Ver `models/README.md` para instrucciones detalladas.

## Variables de entorno

```bash
STOCKFISH_PATH=/ruta/personalizada/stockfish
PORT=5000
```

## Estructura del proyecto

```
chess-vision-ai/
├── app.py                  # Servidor Flask principal
├── config.py               # Configuración
├── requirements.txt
├── src/
│   ├── board_detector.py   # Detección del tablero
│   ├── piece_recognizer.py # Reconocimiento de piezas
│   ├── chess_engine.py     # Integración con Stockfish
│   ├── game_state.py       # Estado de la partida
│   ├── move_tracker.py     # Detección de movimientos
│   └── camera_manager.py   # Manejo de cámara
├── templates/index.html    # Interfaz web
├── static/
│   ├── css/style.css
│   └── js/app.js
└── models/                 # Modelo YOLO (opcional)
```

## Solución de problemas

**La cámara no se detecta:**
- Prueba `camera_id = 1` o `2` si tienes varias cámaras
- En Linux: verifica permisos `sudo usermod -aG video $USER`

**El tablero no se detecta:**
- Asegura buena iluminación uniforme
- El tablero debe ocupar al menos 20% del encuadre
- Evita reflejos directos sobre el tablero
- Usa fondo oscuro detrás del tablero

**Piezas incorrectamente identificadas:**
- Usa **"Corregir posición"** para corrección manual
- Si el tablero es nuevo: usa **"Calibrar colores"** con el tablero vacío

**Stockfish no responde:**
- Verifica: `which stockfish` o `where stockfish`
- Establece: `export STOCKFISH_PATH=/ruta/a/stockfish`
