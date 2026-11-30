"""
1_generador_caos.py
Genera datasets sintéticos basados en el menú real de 'Matambre'
con inyección controlada de caos operativo (corrupción >=5%, retrasos de red,
IDs con tipos mixtos para Join Roto, nulos y outliers).
"""
import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DIR_BATCH = BASE_DIR / "datos_entrada" / "batch"
DIR_STREAM = BASE_DIR / "datos_entrada" / "stream"
CATALOGO_CSV = DIR_BATCH / "catalogo_platillos.csv"

PLATAFORMAS = ["Uber Eats", "Rappi", "Didi Food", "Para Llevar"]
CLIENTES = [
    {"id": 1001, "nombre": "Carlos Mendoza", "rfc": "MECA920514H12", "zona": "Zapopan Centro"},
    {"id": 1002, "nombre": "Andrea Villalobos", "rfc": "VILA951102M34", "zona": "Providencia"},
    {"id": 1003, "nombre": "Luis Fernando Ortiz", "rfc": "OIRL880321H56", "zona": "Chapalita"},
    {"id": 1004, "nombre": "Sofía Castellanos", "rfc": "CASS970819M78", "zona": "Andares"},
    {"id": 1005, "nombre": "Público General", "rfc": "XAXX010101000", "zona": "Mostrador"},
]


def cargar_catalogo():
    with open(CATALOGO_CSV, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def generar_datos_caos(total_pedidos=100, semilla=42):
    random.seed(semilla)
    DIR_BATCH.mkdir(parents=True, exist_ok=True)
    DIR_STREAM.mkdir(parents=True, exist_ok=True)

    catalogo = cargar_catalogo()
    ahora = datetime.now()

    eventos_stream = []
    facturas_batch = []

    for i in range(1, total_pedidos + 1):
        cliente = random.choice(CLIENTES)
        plataforma = random.choice(PLATAFORMAS)
        num_items = random.randint(1, 4)
        seleccion = random.sample(catalogo, num_items)

        items = []
        subtotal = 0.0
        for p in seleccion:
            cant = random.randint(1, 3)
            precio = float(p["precio_venta"])
            items.append({
                "platillo_id": int(p["platillo_id"]),
                "nombre": p["nombre"],
                "cantidad": cant,
                "precio_unitario": precio,
            })
            subtotal += cant * precio

        # Timestamps para simular Watermarking (algunos llegan tarde por falla de red)
        evento_ts = ahora - timedelta(minutes=random.randint(1, 60))
        retraso_red = 0
        if i % 10 == 0:
            retraso_red = random.randint(2, 4)   # Dentro de watermark (5 min) -> válido
        elif i % 25 == 0:
            retraso_red = random.randint(12, 25) # Fuera de watermark (>5 min) -> tardío
        ingesta_ts = evento_ts + timedelta(minutes=retraso_red)

        # Tiempo de entrega real con nulos y outliers para imputación Mediana / KNN
        tiempo_entrega = random.randint(18, 45)
        if i % 12 == 0:
            tiempo_entrega = None  # Dato faltante
        elif i % 33 == 0:
            tiempo_entrega = 780   # Outlier extremo (orden olvidada abierta 13 hrs)

        # RETO DEL JOIN ROTO: 30% de los eventos traen cliente_id como string ("1001")
        cliente_id_crudo = str(cliente["id"]) if i % 3 == 0 else cliente["id"]

        evento = {
            "pedido_id": f"MAT-{1000 + i}",
            "cliente_id": cliente_id_crudo,
            "plataforma": plataforma,
            "event_time": evento_ts.isoformat(timespec="seconds"),
            "ingestion_time": ingesta_ts.isoformat(timespec="seconds"),
            "tiempo_entrega_min": tiempo_entrega,
            "items": items,  # Lista anidada (viola 1FN, se normaliza en Fase 2)
            "total": round(subtotal, 2),
        }

        # INYECCIÓN DE CAOS (~10% registros corruptos para Dead Letter Queue)
        if i % 11 == 0:
            evento["total"] = -85.00              # Viola regla de negocio (total <= 0)
        elif i % 17 == 0:
            evento["items"] = []                  # Pedido sin platillos
        elif i % 23 == 0:
            evento["total"] = "ERROR_PRECIO"      # Viola esquema técnico (no numérico)
        elif i % 29 == 0:
            evento["cliente_id"] = "ID_INVALIDO"  # Falla traducción de llave

        eventos_stream.append(evento)

        # Generar facturas Batch para pedidos facturados (cada 2 pedidos)
        if i % 2 == 0:
            iva = round(subtotal * 0.16, 2)
            factura = {
                "folio": f"FAC-MAT-{2000 + i}",
                "pedido_origen_id": evento["pedido_id"],
                "cliente_id": str(cliente["id"]),  # Texto para probar Join Roto vs SQLite
                "cliente_nombre": cliente["nombre"],
                "rfc": cliente["rfc"],
                "fecha_emision": evento_ts.strftime("%Y-%m-%d"),
                "subtotal": round(subtotal, 2),
                "iva": iva,
                "total": round(subtotal + iva, 2),
                "estado": "PAGADA",
            }
            if i == 20:
                factura["total"] = -10.0  # Factura corrupta -> irá a DLQ
            facturas_batch.append(factura)

    ruta_stream = DIR_STREAM / "eventos_pedidos.jsonl"
    with open(ruta_stream, "w", encoding="utf-8") as f:
        for ev in eventos_stream:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")

    ruta_batch = DIR_BATCH / "facturas_respaldo.json"
    with open(ruta_batch, "w", encoding="utf-8") as f:
        json.dump(facturas_batch, f, indent=2, ensure_ascii=False)

    print(f"[OK] Generados {len(eventos_stream)} eventos Stream en: {ruta_stream}")
    print(f"[OK] Generadas {len(facturas_batch)} facturas Batch en: {ruta_batch}")


if __name__ == "__main__":
    generar_datos_caos()