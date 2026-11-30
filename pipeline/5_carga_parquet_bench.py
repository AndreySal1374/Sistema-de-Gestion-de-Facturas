"""
5_carga_parquet_bench.py
Fase 2: Exportación a Apache Parquet y Benchmark comparativo de rendimiento
analítico (lectura + agregación) frente a archivos CSV planos.
"""
import time
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DIR_PARQUET = BASE_DIR / "salida_analitica" / "parquet"


def exportar_y_medir_benchmark(tablas):
    DIR_PARQUET.mkdir(parents=True, exist_ok=True)

    for nombre in ("dim_clientes", "dim_platillos", "fact_ventas"):
        ruta_pq = DIR_PARQUET / f"{nombre}.parquet"
        tablas[nombre].to_parquet(ruta_pq, engine="pyarrow", index=False)

    # Prueba comparativa replicando 200x el volumen histórico para medir I/O real
    df_grande = pd.concat([tablas["fact_ventas"]] * 200, ignore_index=True)
    ruta_bench_csv = DIR_PARQUET / "_temp_benchmark.csv"
    ruta_bench_pq = DIR_PARQUET / "_temp_benchmark.parquet"

    df_grande.to_csv(ruta_bench_csv, index=False)
    df_grande.to_parquet(ruta_bench_pq, engine="pyarrow", index=False)

    # Medición CSV
    t0 = time.perf_counter()
    res_csv = pd.read_csv(ruta_bench_csv, usecols=["plataforma", "utilidad_bruta"]).groupby("plataforma")["utilidad_bruta"].sum()
    t_csv = (time.perf_counter() - t0) * 1000

    # Medición Apache Parquet (lectura columnar selectiva)
    t0 = time.perf_counter()
    res_pq = pd.read_parquet(ruta_bench_pq, columns=["plataforma", "utilidad_bruta"]).groupby("plataforma")["utilidad_bruta"].sum()
    t_pq = (time.perf_counter() - t0) * 1000

    peso_csv = ruta_bench_csv.stat().st_size / 1024
    peso_pq = ruta_bench_pq.stat().st_size / 1024

    ruta_bench_csv.unlink(missing_ok=True)
    ruta_bench_pq.unlink(missing_ok=True)

    return {
        "filas_evaluadas": len(df_grande),
        "tiempo_csv_ms": round(t_csv, 2),
        "tiempo_parquet_ms": round(t_pq, 2),
        "aceleracion_x": round(t_csv / max(t_pq, 0.01), 2),
        "peso_csv_kb": round(peso_csv, 1),
        "peso_parquet_kb": round(peso_pq, 1),
        "resumen_utilidad": res_pq.to_dict(),
    }