"""
4_transformacion_3fn.py
Fase 2 y 3:
- Normalización 1FN a 3FN (separa dimensiones clientes/platillos y tabla de hechos).
- Solución al Reto del Join Roto (casteo explícito de cliente_id texto -> entero).
- Imputación Estadística: compara Mediana vs KNNImputer para valores nulos y outliers.
"""
import numpy as np
import pandas as pd
from sklearn.impute import KNNImputer


def normalizar_e_imputar(catalogo_raw, pedidos_validos, facturas_validas):
    # ------------------------------------------------------------------
    # 1. Dimensión Platillos (3FN: elimina dependencia transitiva de costos)
    # ------------------------------------------------------------------
    df_platillos = pd.DataFrame(catalogo_raw)
    df_platillos["platillo_id"] = df_platillos["platillo_id"].astype(int)
    df_platillos["costo_produccion"] = df_platillos["costo_produccion"].astype(float)
    df_platillos["precio_venta"] = df_platillos["precio_venta"].astype(float)
    df_platillos["margen_unitario"] = (
        df_platillos["precio_venta"] - df_platillos["costo_produccion"]
    ).round(2)

    # ------------------------------------------------------------------
    # 2. Normalización 1FN: explotar lista anidada `items` por pedido
    # ------------------------------------------------------------------
    filas_detalle = []
    for p in pedidos_validos:
        # RETO DEL JOIN ROTO: estandarizamos cliente_id (ej. "1001" -> 1001)
        cliente_id_norm = int(str(p["cliente_id"]).strip())
        for item in p["items"]:
            filas_detalle.append({
                "pedido_id": p["pedido_id"],
                "cliente_id": cliente_id_norm,
                "plataforma": p["plataforma"],
                "event_time": p["event_time"],
                "tiempo_entrega_crudo": p["tiempo_entrega_min"],
                "platillo_id": int(item["platillo_id"]),
                "cantidad": int(item["cantidad"]),
                "precio_unitario": float(item["precio_unitario"]),
                "importe_linea": round(int(item["cantidad"]) * float(item["precio_unitario"]), 2),
            })

    df_hechos = pd.DataFrame(filas_detalle)

    # ------------------------------------------------------------------
    # 3. Imputación Estadística (Outliers + Nulos: Mediana vs KNN)
    # ------------------------------------------------------------------
    # Tratamos outliers extremos (>120 min en comida rápida) como NaN antes de imputar
    serie_limpia = df_hechos["tiempo_entrega_crudo"].astype(float).copy()
    serie_limpia[serie_limpia > 120] = np.nan

    mediana_val = float(serie_limpia.median())
    df_hechos["tiempo_entrega_mediana"] = serie_limpia.fillna(mediana_val).round(1)

    # Imputación multivariada con KNN usando cantidad e importe_linea como vecinos
    matriz_knn = df_hechos[["cantidad", "importe_linea"]].copy()
    matriz_knn["tiempo"] = serie_limpia
    imputador_knn = KNNImputer(n_neighbors=3)
    df_hechos["tiempo_entrega_knn"] = np.round(
        imputador_knn.fit_transform(matriz_knn)[:, 2], 1
    )

    # ------------------------------------------------------------------
    # 4. Cruce (Join) con Catálogo y Facturas Batch usando llave limpia
    # ------------------------------------------------------------------
    df_facturas = pd.DataFrame(facturas_validas)
    if not df_facturas.empty:
        df_facturas["cliente_id"] = df_facturas["cliente_id"].astype(str).str.strip().astype(int)
        df_dim_clientes = (
            df_facturas[["cliente_id", "cliente_nombre", "rfc"]]
            .drop_duplicates(subset=["cliente_id"])
            .reset_index(drop=True)
        )
        # Join entre pedidos Stream y Facturas Batch (antes roto por tipos str vs int)
        facturas_por_pedido = df_facturas[df_facturas["pedido_origen_id"].notna()][
            ["pedido_origen_id", "folio", "estado"]
        ].drop_duplicates(subset=["pedido_origen_id"])

        df_hechos = df_hechos.merge(
            facturas_por_pedido,
            left_on="pedido_id",
            right_on="pedido_origen_id",
            how="left",
        )
        df_hechos["folio_factura"] = df_hechos["folio"].fillna("SIN_FACTURA")
        df_hechos.drop(columns=["pedido_origen_id", "folio", "estado"], inplace=True)
    else:
        df_dim_clientes = pd.DataFrame(columns=["cliente_id", "cliente_nombre", "rfc"])
        df_hechos["folio_factura"] = "SIN_FACTURA"

    # Enriquecer con costo de producción desde dim_platillos para utilidad neta
    df_hechos = df_hechos.merge(
        df_platillos[["platillo_id", "nombre", "categoria", "costo_produccion"]],
        on="platillo_id",
        how="left",
    )
    df_hechos["utilidad_bruta"] = (
        df_hechos["importe_linea"] - (df_hechos["costo_produccion"] * df_hechos["cantidad"])
    ).round(2)

    return {
        "dim_clientes": df_dim_clientes,
        "dim_platillos": df_platillos,
        "fact_ventas": df_hechos,
        "stats_imputacion": {
            "mediana": mediana_val,
            "media_con_outliers": round(float(df_hechos["tiempo_entrega_crudo"].dropna().mean()), 2),
        },
    }