# Blueprint de Arquitectura y Gobernanza de Datos — "Matambre" (v1.0.0)

## 0. Nombres integrantes
Andrey Salcedo Hernandez
Diego Emiliano Olivares Silva

## 1. Contexto y Modalidad "Proyecto Puente"
Este proyecto acopla el **Sistema de Gestión de Facturas (OLTP en Python + SQLite)** desarrollado previamente como aplicación de escritorio, con una **Arquitectura Analítica Híbrida (OLAP)** diseñada para el negocio real de comida rápida **"Matambre"** (hamburguesas, snacks y bebidas vendidas en mostrador y plataformas de delivery).
Mencion no pagada (100% recomendado)

---

## 2. Modelo Conceptual (Independiente de la Tecnología)
Entidades principales del dominio de negocio y sus cardinalidades:

* **CLIENTE** (`1`) ──< realiza >── (`N`) **PEDIDO**
* **PEDIDO** (`1`) ──< contiene >── (`N`) **DETALLE_VENTA**
* **PLATILLO** (`1`) ──< se incluye en >── (`N`) **DETALLE_VENTA**
* **PEDIDO** (`1`) ──< genera opcionalmente (0..1) >── **FACTURA**

---

## 3. Diagrama de Arquitectura Híbrida (End-to-End)

```text
[FUENTES OPERATIVAS]                 [INGESTA HÍBRIDA]            [CALIDAD Y LIMPIEZA]          [CAPA ANALÍTICA]
                                                                                                 
facturas.db (SQLite ?mode=ro) ──┐                                                               ┌─> dim_clientes.parquet
catalogo_platillos.csv ─────────┼─> Batch Nocturno ────┐                                        ├─> dim_platillos.parquet
facturas_respaldo.json ─────────┘                      ├─> Escudo Validación ──> Transformación ┼─> fact_ventas.parquet
                                                       │   (Esquema + Negocio)   (3FN, Join Roto,
eventos_pedidos.jsonl (Apps) ─────> Stream + Watermark ┘          │               Mediana / KNN)
                                    (Ventana <= 5 min)            ▼
                                                         Dead Letter Queue
                                                         (errores_dlq.csv)
```

### Justificación del Paradigma: **ELT (Extract, Load, Transform)**
Se adopta un enfoque **ELT** híbrido: los datos crudos se extraen de las fuentes heterogéneas (SQLite transaccional, CSV plano, JSON jerárquico y Stream JSONL), pasan por una aduana ligera de validación (DLQ) y se cargan en memoria columnar (Pandas/PyArrow) donde se ejecutan las transformaciones pesadas (explosión 1FN–3FN, resolución de tipos de llave e imputación KNN), aprovechando la velocidad vectorizada del motor analítico.

---

## 4. Gobernanza: Data Lineage (Linaje de Datos)

### Flujo de Origen a Destino por Tabla y Columna
* `facturas.db (facturas.folio, total, estado)` + `facturas_respaldo.json` -> `fact_ventas.parquet (folio_factura)` y `dim_clientes.parquet (cliente_id, cliente_nombre, rfc)`
* `catalogo_platillos.csv (platillo_id, nombre, categoria, costo_produccion, precio_venta)` -> `dim_platillos.parquet (margen_unitario)` y `fact_ventas.parquet (utilidad_bruta)`
* `eventos_pedidos.jsonl (pedido_id, cliente_id, items[], tiempo_entrega_min)` -> `fact_ventas.parquet (cantidad, importe_linea, tiempo_entrega_mediana, tiempo_entrega_knn)`

### Escenario de Análisis de Impacto
> **Pregunta:** *"Si mañana se renombra o elimina la columna `costo_produccion` en `catalogo_platillos.csv`, ¿qué tablas intermedias y qué reportes finales se rompen?"*
>
> **Respuesta de Impacto:**
> 1. **Fallo en Nodo 4 (`4_transformacion_3fn.py`):** Colapsa el cálculo de `margen_unitario` en `dim_platillos` y la derivación de `utilidad_bruta` (`importe_linea - costo_produccion * cantidad`) en `fact_ventas`.
> 2. **Tablas Destino Afectadas:** `dim_platillos.parquet` y `fact_ventas.parquet` no se actualizan (el orquestador ejecuta 3 reintentos vía política `Retry` y aborta antes de corromper la capa Parquet).
> 3. **Reportes Finales Rotos:** El tablero de **Rentabilidad Neta por Platillo y Plataforma** pierde el cálculo de margen operativo, dejando visibles únicamente los ingresos brutos.

---

## 5. Catálogo de Datos (Vista de Referencia vs. Vista Operativa)

| Tabla / Archivo | Vista de Referencia (Negocio) | Vista Operativa (Gobernanza y Metadatos) |
| :--- | :--- | :--- |
| **`fact_ventas.parquet`** | Registro histórico desglosado por platillo vendido, canal (Uber Eats, Rappi, Didi, Mostrador), factura vinculada y utilidad bruta. | **Propietario:** Operaciones Matambre. **Formato:** Apache Parquet (Snappy). **Llaves:** `pedido_id`, `platillo_id` (FK), `cliente_id` (FK). **Actualización:** Micro-batch + Cierre nocturno. |
| **`dim_platillos.parquet`** | Menú oficial de Matambre con precios de carta, costo de insumos y ganancia unitaria por producto. | **Propietario:** Administración Cocina. **PK:** `platillo_id` (`int64`). **Origen:** `catalogo_platillos.csv`. **Acceso:** Lectura analítica; edición restringida a gerencia. |
| **`dim_clientes.parquet`** | Padrón limpio de clientes frecuentes y público general para facturación. | **Propietario:** Facturación. **PK:** `cliente_id` (`int64`). **PII/Seguridad:** Contiene `rfc` y `cliente_nombre`; requiere enmascaramiento para analistas externos. |
| **`errores_dlq.csv`** | Bitácora de pedidos o facturas rechazadas por errores de captura o fallos de app. | **Propietario:** Ingeniería de Datos. **Retención:** 30 días para auditoría y reprocesamiento manual. |

---

## 6. Justificación FinOps (Batch Nocturno vs. Stream 24/7)
* **Procesamiento Batch Nocturno (Cierre 23:30 hrs):** Consolida facturas del día y cruce de costos en una sola ejecución de **< 1 segundo**, permitiendo apagar el cómputo analítico el **99% del día** (ahorro estimado de ~95% en instancias cloud frente a un clúster encendido 24/7).
* **Micro-batch / Stream con Watermarking (5 min):** En lugar de mantener un clúster complejo de streaming continuo (ej. Kafka + Spark Streaming 24/7), se procesan micro-lotes ligeros durante el horario de servicio (13:00 a 23:00 hrs) con una ventana de tolerancia de 5 minutos para retrasos de red, equilibrando frescura operativa y costo mínimo para un emprendimiento gastronómico.
* **Compresión Apache Parquet:** Reduce el almacenamiento de **4,388.9 KB (CSV)** a **35.3 KB (Parquet)** (~99% de ahorro en disco y transferencia de red).
