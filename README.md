# Sistema de Gestión de Facturas

Aplicación de escritorio desarrollada en **Python** con **PySide6 (Qt)** y **SQLite** para el registro, consulta, control de estados e intercambio de facturas en formatos **JSON** y **XML**.

---

## Características Principales

* **Autenticación y Registro de Usuarios:** Inicio de sesión y creación de cuentas con almacenamiento seguro de contraseñas mediante hash SHA-256.
* **Captura Ágil de Facturas:**
  * Generación automática de folios consecutivos por año (`FAC-AAAA-000001`) mediante transacciones atómicas.
  * Agrupación automática de productos repetidos con el mismo precio unitario.
  * Edición rápida con doble clic sobre cualquier celda (producto, cantidad o precio) y flujo continuo con la tecla `Enter`.
* **Consulta Maestro–Detalle y Filtros en Tiempo Real:**
  * Búsqueda instantánea por folio o nombre de cliente combinable con filtros por estado (`PENDIENTE`, `PAGADA`, `CANCELADA`) y rango de fechas.
  * Visualización sincronizada de los productos de cada factura e indicadores dinámicos de montos pagados y pendientes.
* **Control de Ciclo de Vida:** Transición bidireccional entre `PENDIENTE` y `PAGADA`, y cancelación irreversible (`CANCELADA`).
* **Importación y Exportación (JSON / XML):** Serialización y deserialización validada con detección y resolución automática de folios duplicados al importar.

---

## Estructura del Proyecto

```text
Sistema-de-Gestion-de-Facturas/
├── main.py                      # Punto de entrada y composición de dependencias
├── models.py                    # Entidades de dominio y validaciones (Usuario, Factura, DetalleFactura)
├── database.py                  # Conexión SQLite, esquema relacional y repositorios (CRUD)
├── file_manager.py              # Exportación e importación en JSON y XML (Patrón Estrategia)
├── ui/
│   ├── login_window.py          # Ventana modal de inicio de sesión y registro
│   ├── main_window.py           # Panel principal maestro-detalle, filtros y acciones
│   └── nueva_factura_dialog.py  # Diálogo modal de captura de nuevas facturas
├── requirements.txt             # Dependencias del proyecto
├── .gitignore                   # Exclusión de archivos temporales y BD local
└── README.md                    # Documentación del repositorio
```

Inicializa el sistema ejecutando 'main.py'
Al ejecutarse por primera vez, el sistema creará automáticamente el archivo de base de datos facturas.db junto con una cuenta de administrador predeterminada:

Usuario: admin

Contraseña: admin123

(También puedes registrar nuevas cuentas directamente desde la pestaña Crear Cuenta en la pantalla de inicio).

Arquitectura y Patrones Aplicados
Arquitectura en Capas: Separación estricta entre Dominio (models.py), Persistencia (database.py), E/S de Archivos (file_manager.py) y Presentación (ui/).

Patrón Repositorio: Aislamiento total de consultas SQL parametrizadas y transacciones atómicas en UsuarioRepository y FacturaRepository.

Patrón Estrategia: Interfaz abstracta ManejadorArchivoFactura implementada por ManejadorJSON y ManejadorXML para permitir extensibilidad a nuevos formatos sin modificar la interfaz gráfica.

Inyección de Dependencias: Centralizada en main.py como raíz de composición.
