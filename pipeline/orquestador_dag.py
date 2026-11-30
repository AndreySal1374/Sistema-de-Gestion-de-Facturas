"""
orquestador_dag.py
Fase 4: Orquestación DAG con dependencias explícitas y política Retry
ante fallos temporales de lectura/conexión.
"""
import importlib
import time
from datetime import datetime

gen = importlib.import_module("1_generador_caos")
ing = importlib.import_module("2_ingesta_hibrida")
cal = importlib.import_module("3_escudo_calidad_dlq")
trf = importlib.import_module("4_transformacion_3fn")
parq = importlib.import_module("5_carga_parquet_bench")


def ejecutar_tarea_con_retry(nombre_tarea, funcion, *args, max_reintentos=3, espera_seg=1.5):
    for intento in range(1, max_reintentos + 1):
        try:
            inicio = time.perf_counter()
            resultado = funcion(*args)
            duracion = (time.perf_counter() - inicio) * 1000
            print(f"  [OK] Tarea '{nombre_tarea}' completada en {duracion:.1f} ms (intento {intento})")
            return resultado
        except Exception as error:
            print(f"  [RETRY {intento}/{max_reintentos}] Fallo en '{nombre_tarea}': {error}")
            if intento == max_reintentos:
                raise
            time.sleep(espera_seg * intento)


def correr_dag_matambre():
    print("=" * 68)
    print(f"DAG PIPELINE ANALÍTICO MATAMBRE | Inicio: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 68)

    # Nodo 1: Simulación de fuentes con caos controlado
    ejecutar_tarea_con_retry("1_generacion_fuentes_caos", gen.generar_datos_caos)

    # Nodo 2: Ingesta Híbrida (Batch + Stream con Watermarking)
    datos_batch = ejecutar_tarea_con_retry("2a_ingesta_batch", ing.extraer_batch)
    pedidos_ok, pedidos_tardios = ejecutar_tarea_con_retry(
        "2b_ingesta_stream_watermark", ing.extraer_stream_con_watermarking
    )

    # Nodo 3: Escudo de Calidad y envío a Dead Letter Queue (DLQ)
    ped_limpios, dlq_ped = ejecutar_tarea_con_retry(
        "3a_validacion_stream", cal.validar_pedidos_stream, pedidos_ok
    )
    fac_limpias, dlq_fac = ejecutar_tarea_con_retry(
        "3b_validacion_batch", cal.validar_facturas_batch, datos_batch["facturas"]
    )
    total_dlq = dlq_ped + dlq_fac
    ruta_dlq = ejecutar_tarea_con_retry("3c_persistencia_dlq", cal.guardar_dlq, total_dlq)

    # Nodo 4: Transformación 3FN, Join Roto e Imputación Mediana vs KNN
    tablas = ejecutar_tarea_con_retry(
        "4_normalizacion_3fn_imputacion",
        trf.normalizar_e_imputar,
        datos_batch["catalogo"],
        ped_limpios,
        fac_limpias,
    )

    # Nodo 5: Carga a Apache Parquet y Benchmark vs CSV
    bench = ejecutar_tarea_con_retry(
        "5_carga_parquet_benchmark", parq.exportar_y_medir_benchmark, tablas
    )

    print("\n" + "-" * 68)
    print("RESUMEN EJECUTIVO DE EJECUCIÓN:")
    print(f"  * Eventos Stream descartados por Watermark (>5 min): {len(pedidos_tardios)}")
    print(f"  * Registros corruptos aislados en DLQ: {len(total_dlq)} -> {ruta_dlq.name}")
    print(
        f"  * Imputación tiempo entrega: Mediana = {tablas['stats_imputacion']['mediana']} min "
        f"(vs Media distorsionada por outliers = {tablas['stats_imputacion']['media_con_outliers']} min)"
    )
    print(
        f"  * Benchmark ({bench['filas_evaluadas']:,} filas): "
        f"CSV = {bench['tiempo_csv_ms']} ms ({bench['peso_csv_kb']} KB) vs "
        f"Parquet = {bench['tiempo_parquet_ms']} ms ({bench['peso_parquet_kb']} KB) "
        f"[Aceleración: {bench['aceleracion_x']}x]"
    )
    print("=" * 68)


if __name__ == "__main__":
    correr_dag_matambre()