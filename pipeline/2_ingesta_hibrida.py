"""
2_ingesta_hibrida.py
Fase 1: Ingesta Híbrida (Batch + Stream con Watermarking).
- Batch: Lee facturas.db en modo solo lectura (?mode=ro) respetando su esquema real
  (id, folio, cliente, fecha, total, estado, usuario_id), catalogo_platillos.csv
  y facturas_respaldo.json.
- Stream: Lee eventos_pedidos.jsonl aplicando Watermarking (ventana de 5 minutos)
  para tolerar eventos retrasados por fallos de red y descartar los extemporáneos.
"""
import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_OLTP = BASE_DIR / "facturas.db"
DIR_BATCH = BASE_DIR / "datos_entrada" / "batch"
DIR_STREAM = BASE_DIR / "datos_entrada" / "stream"

WATERMARK_TOLERANCIA_MIN = 5


def extraer_batch():
    """Extracción nocturna (Batch) de fuentes relacionales, planas y jerárquicas."""
    # 1. Catálogo de platillos (CSV)
    with open(DIR_BATCH / "catalogo_platillos.csv", encoding="utf-8") as f:
        catalogo = list(csv.DictReader(f))

    # 2. Facturas respaldo (JSON)
    with open(DIR_BATCH / "facturas_respaldo.json", encoding="utf-8") as f:
        facturas_json = json.load(f)

    # 3. Facturas operativas desde SQLite (SOLO LECTURA, esquema real de facturas.db)
    facturas_sqlite = []
    if DB_OLTP.exists():
        uri = f"{DB_OLTP.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        try:
            filas = conn.execute(
                """
                SELECT id, folio, cliente, fecha, total, estado, usuario_id
                FROM facturas
                """
            ).fetchall()
            for r in filas:
                total_val = float(r["total"])
                subtotal_val = round(total_val / 1.16, 2)
                iva_val = round(total_val - subtotal_val, 2)

                facturas_sqlite.append({
                    "folio": r["folio"],
                    "pedido_origen_id": None,
                    "cliente_id": 1005,  # Público general por defecto en OLTP
                    "cliente_nombre": r["cliente"],
                    "rfc": "XAXX010101000",  # RFC genérico público en general
                    "fecha_emision": r["fecha"],
                    "subtotal": subtotal_val,
                    "iva": iva_val,
                    "total": total_val,
                    "estado": r["estado"],
                    "fuente": "SQLite_OLTP",
                })
        finally:
            conn.close()

    for fj in facturas_json:
        fj["fuente"] = "JSON_Batch"

    return {
        "catalogo": catalogo,
        "facturas": facturas_sqlite + facturas_json,
    }


def extraer_stream_con_watermarking():
    """
    Lee el flujo de pedidos y aplica lógica de Watermarking:
    - Retraso <= 5 min: aceptado dentro de la ventana de tolerancia.
    - Retraso > 5 min: marcado como evento tardío fuera de watermark.
    """
    ruta_stream = DIR_STREAM / "eventos_pedidos.jsonl"
    aceptados = []
    tardios_fuera_ventana = []

    with open(ruta_stream, encoding="utf-8") as f:
        for linea in f:
            if not linea.strip():
                continue
            evento = json.loads(linea)
            ev_time = datetime.fromisoformat(evento["event_time"])
            ing_time = datetime.fromisoformat(evento["ingestion_time"])
            retraso_min = (ing_time - ev_time).total_seconds() / 60.0
            evento["retraso_red_min"] = round(retraso_min, 2)

            if retraso_min <= WATERMARK_TOLERANCIA_MIN:
                aceptados.append(evento)
            else:
                tardios_fuera_ventana.append(evento)

    return aceptados, tardios_fuera_ventana


if __name__ == "__main__":
    batch = extraer_batch()
    stream_ok, stream_tardios = extraer_stream_con_watermarking()
    print(f"[Batch] Catálogo: {len(batch['catalogo'])} platillos | Facturas: {len(batch['facturas'])}")
    print(f"[Stream] Aceptados en ventana: {len(stream_ok)} | Fuera de watermark (>5m): {len(stream_tardios)}")