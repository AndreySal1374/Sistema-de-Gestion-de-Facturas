"""
3_escudo_calidad_dlq.py
Fase 3: Escudo de Validación Continua (Esquema + Negocio) y Dead Letter Queue (DLQ).
Separa y persiste registros corruptos para auditoría sin detener el pipeline.
"""
import csv
import json
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DIR_DLQ = BASE_DIR / "salida_analitica" / "dlq"


def validar_pedidos_stream(eventos):
    validos = []
    errores_dlq = []

    for ev in eventos:
        motivo = None
        # 1. Validación de esquema técnico
        try:
            total = float(ev.get("total"))
            int(str(ev.get("cliente_id")).strip())
            if not isinstance(ev.get("items"), list):
                raise ValueError("items no es lista")
        except (TypeError, ValueError) as exc:
            motivo = f"Error de esquema: {exc}"

        # 2. Validación de reglas de negocio (constraints)
        if motivo is None:
            if total <= 0:
                motivo = f"Regla de negocio: total no positivo ({total})"
            elif len(ev["items"]) == 0:
                motivo = "Regla de negocio: pedido sin platillos"
            elif any(int(it.get("cantidad", 0)) <= 0 for it in ev["items"]):
                motivo = "Regla de negocio: cantidad <= 0 en platillo"

        if motivo:
            errores_dlq.append({
                "timestamp_dlq": datetime.now().isoformat(timespec="seconds"),
                "origen": "Stream_Pedidos",
                "registro_id": ev.get("pedido_id", "SIN_ID"),
                "motivo_fallo": motivo,
                "payload_crudo": json.dumps(ev, ensure_ascii=False),
            })
        else:
            ev["total"] = total
            validos.append(ev)

    return validos, errores_dlq


def validar_facturas_batch(facturas):
    validas = []
    errores_dlq = []

    for fac in facturas:
        motivo = None
        try:
            total = float(fac.get("total"))
            subtotal = float(fac.get("subtotal"))
            int(str(fac.get("cliente_id")).strip())
        except (TypeError, ValueError) as exc:
            motivo = f"Error de esquema: {exc}"

        if motivo is None:
            if total <= 0 or subtotal < 0:
                motivo = f"Regla de negocio: montos inválidos (subtotal={subtotal}, total={total})"
            elif not str(fac.get("rfc", "")).strip():
                motivo = "Regla de negocio: RFC vacío"

        if motivo:
            errores_dlq.append({
                "timestamp_dlq": datetime.now().isoformat(timespec="seconds"),
                "origen": fac.get("fuente", "Batch_Facturas"),
                "registro_id": fac.get("folio", "SIN_FOLIO"),
                "motivo_fallo": motivo,
                "payload_crudo": json.dumps(fac, ensure_ascii=False),
            })
        else:
            fac["total"] = total
            fac["subtotal"] = subtotal
            validas.append(fac)

    return validas, errores_dlq


def guardar_dlq(registros_dlq):
    DIR_DLQ.mkdir(parents=True, exist_ok=True)
    ruta_dlq = DIR_DLQ / "errores_dlq.csv"
    campos = ["timestamp_dlq", "origen", "registro_id", "motivo_fallo", "payload_crudo"]
    with open(ruta_dlq, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writeheader()
        writer.writerows(registros_dlq)
    return ruta_dlq