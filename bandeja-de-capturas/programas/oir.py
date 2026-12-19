"""Oído de Hermes (D-80): pasa un audio a texto con faster-whisper (modelo «small», en el procesador).
Uso: oir.py ENTRADA SALIDA [IDIOMA]   Escribe el texto en SALIDA.
Original en el proyecto Hermes: 02_Material-interno/servidor/voz/. En el servidor: /opt/data/voz/oir.py
"""
import os
import sys

os.environ.setdefault("HF_HOME", "/opt/data/.cache/huggingface")   # el modelo ya descargado
from faster_whisper import WhisperModel  # noqa: E402

entrada, salida = sys.argv[1], sys.argv[2]
idioma = (sys.argv[3] if len(sys.argv) > 3 else "") or "es"
try:
    modelo = WhisperModel("small", device="cpu", compute_type="int8", local_files_only=True)
except Exception:  # noqa: BLE001  primera vez: lo descarga
    modelo = WhisperModel("small", device="cpu", compute_type="int8")
segmentos, _ = modelo.transcribe(entrada, language=idioma)
texto = " ".join(s.text.strip() for s in segmentos).strip()
with open(salida, "w", encoding="utf-8") as f:
    f.write(texto + "\n")
