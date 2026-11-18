from datetime import datetime
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QComboBox,
    QDateEdit,
    QCheckBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QGroupBox,
    QSplitter,
    QFileDialog,
    QMessageBox,
    QFrame,
)
from PySide6.QtGui import QColor, QFont
from PySide6.QtCore import Qt, QDate

from models import Usuario, Factura
from database import FacturaRepository
from file_manager import ManejadorArchivoFactura, ManejadorJSON, ManejadorXML
from ui.nueva_factura_dialog import NuevaFacturaDialog


class MainWindow(QMainWindow):
    """Ventana principal del sistema: consulta, filtrado, gestión de estados y archivos."""

    def __init__(
        self,
        factura_repo: FacturaRepository,
        usuario_actual: Usuario,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.factura_repo = factura_repo
        self.usuario_actual = usuario_actual
        self.cerrar_sesion_solicitada = False

        self.facturas_cache: list[Factura] = []
        self.facturas_filtradas: list[Factura] = []

        self.setWindowTitle("Sistema de Gestión de Facturas")
        self.setMinimumSize(1020, 680)
        self._construir_interfaz()
        self._cargar_datos_bd()

    def _construir_interfaz(self) -> None:
        contenedor = QWidget()
        self.setCentralWidget(contenedor)
        layout_principal = QVBoxLayout(contenedor)
        layout_principal.setSpacing(12)
        layout_principal.setContentsMargins(18, 14, 18, 14)

        # --- 1. Barra superior (Título y sesión) ---
        barra_superior = QHBoxLayout()
        titulo = QLabel("Panel de Facturación")
        titulo.setStyleSheet("font-size: 20px; font-weight: bold;")
        barra_superior.addWidget(titulo)

        barra_superior.addStretch()

        lbl_usuario = QLabel(f"Usuario activo: {self.usuario_actual.username}")
        lbl_usuario.setStyleSheet("font-weight: bold; padding-right: 10px;")
        barra_superior.addWidget(lbl_usuario)

        self.btn_cerrar_sesion = QPushButton("Cerrar sesión")
        self.btn_cerrar_sesion.clicked.connect(self._cerrar_sesion)
        barra_superior.addWidget(self.btn_cerrar_sesion)

        layout_principal.addLayout(barra_superior)

        # --- 2. Barra de búsqueda y filtros ---
        grupo_filtros = QGroupBox("Búsqueda y Filtros")
        layout_filtros = QHBoxLayout(grupo_filtros)
        layout_filtros.setSpacing(10)

        layout_filtros.addWidget(QLabel("Buscar:"))
        self.input_busqueda = QLineEdit()
        self.input_busqueda.setPlaceholderText("Folio o nombre del cliente...")
        self.input_busqueda.setClearButtonEnabled(True)
        layout_filtros.addWidget(self.input_busqueda, stretch=2)

        layout_filtros.addWidget(QLabel("Estado:"))
        self.combo_filtro_estado = QComboBox()
        self.combo_filtro_estado.addItems(["TODOS", "PENDIENTE", "PAGADA", "CANCELADA"])
        layout_filtros.addWidget(self.combo_filtro_estado)

        separador = QFrame()
        separador.setFrameShape(QFrame.VLine)
        separador.setFrameShadow(QFrame.Sunken)
        layout_filtros.addWidget(separador)

        self.chk_fecha = QCheckBox("Rango de fechas:")
        layout_filtros.addWidget(self.chk_fecha)

        self.fecha_desde = QDateEdit()
        self.fecha_desde.setCalendarPopup(True)
        self.fecha_desde.setDisplayFormat("yyyy-MM-dd")
        self.fecha_desde.setDate(QDate.currentDate().addMonths(-1))
        self.fecha_desde.setEnabled(False)
        layout_filtros.addWidget(self.fecha_desde)

        layout_filtros.addWidget(QLabel("a"))

        self.fecha_hasta = QDateEdit()
        self.fecha_hasta.setCalendarPopup(True)
        self.fecha_hasta.setDisplayFormat("yyyy-MM-dd")
        self.fecha_hasta.setDate(QDate.currentDate())
        self.fecha_hasta.setEnabled(False)
        layout_filtros.addWidget(self.fecha_hasta)

        self.btn_limpiar_filtros = QPushButton("Limpiar filtros")
        layout_filtros.addWidget(self.btn_limpiar_filtros)

        layout_principal.addWidget(grupo_filtros)

        # --- 3. Barra de acciones principales y archivos ---
        barra_acciones = QHBoxLayout()
        barra_acciones.setSpacing(8)

        self.btn_nueva = QPushButton("+ Nueva Factura")
        self.btn_nueva.setMinimumHeight(34)
        self.btn_nueva.setStyleSheet("font-weight: bold; padding: 0 14px;")
        barra_acciones.addWidget(self.btn_nueva)

        self.btn_pagar = QPushButton("Marcar Pagada")
        self.btn_pagar.setMinimumHeight(34)
        barra_acciones.addWidget(self.btn_pagar)

        self.btn_pendiente = QPushButton("Marcar Pendiente")
        self.btn_pendiente.setMinimumHeight(34)
        barra_acciones.addWidget(self.btn_pendiente)

        self.btn_cancelar = QPushButton("Cancelar Factura")
        self.btn_cancelar.setMinimumHeight(34)
        barra_acciones.addWidget(self.btn_cancelar)

        self.btn_eliminar = QPushButton("Eliminar")
        self.btn_eliminar.setMinimumHeight(34)
        barra_acciones.addWidget(self.btn_eliminar)

        barra_acciones.addStretch()

        self.btn_exportar_json = QPushButton("Exportar JSON")
        self.btn_exportar_json.setMinimumHeight(34)
        barra_acciones.addWidget(self.btn_exportar_json)

        self.btn_exportar_xml = QPushButton("Exportar XML")
        self.btn_exportar_xml.setMinimumHeight(34)
        barra_acciones.addWidget(self.btn_exportar_xml)

        self.btn_importar = QPushButton("Importar Archivo")
        self.btn_importar.setMinimumHeight(34)
        barra_acciones.addWidget(self.btn_importar)

        layout_principal.addLayout(barra_acciones)

        # --- 4. Vista Maestro-Detalle (Splitter vertical) ---
        splitter = QSplitter(Qt.Vertical)

        # Panel superior: Tabla maestra de facturas
        grupo_maestro = QGroupBox("Facturas Registradas")
        layout_maestro = QVBoxLayout(grupo_maestro)
        self.tabla_facturas = QTableWidget(0, 5)
        self.tabla_facturas.setHorizontalHeaderLabels(
            ["Folio", "Cliente", "Fecha", "Total", "Estado"]
        )
        self.tabla_facturas.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tabla_facturas.setColumnWidth(0, 160)
        self.tabla_facturas.setColumnWidth(2, 120)
        self.tabla_facturas.setColumnWidth(3, 130)
        self.tabla_facturas.setColumnWidth(4, 120)
        self.tabla_facturas.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla_facturas.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla_facturas.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout_maestro.addWidget(self.tabla_facturas)
        splitter.addWidget(grupo_maestro)

        # Panel inferior: Tabla de productos de la factura seleccionada
        grupo_detalle = QGroupBox("Detalle de Productos de la Factura Seleccionada")
        layout_detalle = QVBoxLayout(grupo_detalle)
        self.tabla_detalles = QTableWidget(0, 4)
        self.tabla_detalles.setHorizontalHeaderLabels(
            ["Producto", "Cantidad", "Precio Unitario", "Subtotal"]
        )
        self.tabla_detalles.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabla_detalles.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla_detalles.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout_detalle.addWidget(self.tabla_detalles)
        splitter.addWidget(grupo_detalle)

        splitter.setSizes([340, 200])
        layout_principal.addWidget(splitter, stretch=1)

        # --- 5. Barra inferior de resumen financiero ---
        barra_resumen = QHBoxLayout()
        self.lbl_conteo = QLabel("Mostrando: 0 facturas")
        barra_resumen.addWidget(self.lbl_conteo)

        barra_resumen.addStretch()

        self.lbl_total_pagado = QLabel("Pagado: $0.00")
        self.lbl_total_pagado.setStyleSheet("color: #4cd964; font-weight: bold; padding-right: 16px;")
        barra_resumen.addWidget(self.lbl_total_pagado)

        self.lbl_total_pendiente = QLabel("Pendiente: $0.00")
        self.lbl_total_pendiente.setStyleSheet("color: #f0ad4e; font-weight: bold;")
        barra_resumen.addWidget(self.lbl_total_pendiente)

        layout_principal.addLayout(barra_resumen)

        # --- Conexiones de eventos ---
        self.input_busqueda.textChanged.connect(lambda _: self._aplicar_filtros())
        self.combo_filtro_estado.currentTextChanged.connect(lambda _: self._aplicar_filtros())
        self.chk_fecha.toggled.connect(self._alternar_filtro_fecha)
        self.fecha_desde.dateChanged.connect(lambda _: self._aplicar_filtros())
        self.fecha_hasta.dateChanged.connect(lambda _: self._aplicar_filtros())
        self.btn_limpiar_filtros.clicked.connect(self._limpiar_filtros)

        self.tabla_facturas.itemSelectionChanged.connect(self._al_seleccionar_factura)

        self.btn_nueva.clicked.connect(self._nueva_factura)
        self.btn_pagar.clicked.connect(lambda: self._cambiar_estado_factura("PAGADA"))
        self.btn_pendiente.clicked.connect(lambda: self._cambiar_estado_factura("PENDIENTE"))
        self.btn_cancelar.clicked.connect(self._cancelar_factura)
        self.btn_eliminar.clicked.connect(self._eliminar_factura)

        self.btn_exportar_json.clicked.connect(lambda: self._exportar_factura("JSON"))
        self.btn_exportar_xml.clicked.connect(lambda: self._exportar_factura("XML"))
        self.btn_importar.clicked.connect(self._importar_factura)

    def _cargar_datos_bd(self, factura_id_objetivo: int | None = None) -> None:
        """Recarga las facturas desde SQLite conservando la selección actual."""
        if factura_id_objetivo is None:
            seleccionada = self._obtener_factura_seleccionada(mostrar_aviso=False)
            if seleccionada:
                factura_id_objetivo = seleccionada.id

        self.facturas_cache = self.factura_repo.listar_todas()
        self._aplicar_filtros(factura_id_objetivo)

    def _alternar_filtro_fecha(self, activo: bool) -> None:
        self.fecha_desde.setEnabled(activo)
        self.fecha_hasta.setEnabled(activo)
        self._aplicar_filtros()

    def _limpiar_filtros(self) -> None:
        self.input_busqueda.clear()
        self.combo_filtro_estado.setCurrentIndex(0)
        self.chk_fecha.setChecked(False)
        self._aplicar_filtros()

    def _aplicar_filtros(self, factura_id_objetivo: int | None = None) -> None:
        """Filtra en memoria por texto, estado y rango de fechas en tiempo real."""
        texto = self.input_busqueda.text().strip().lower()
        estado_filtro = self.combo_filtro_estado.currentText()
        usar_fechas = self.chk_fecha.isChecked()
        desde_str = self.fecha_desde.date().toString("yyyy-MM-dd")
        hasta_str = self.fecha_hasta.date().toString("yyyy-MM-dd")

        self.facturas_filtradas = []
        for factura in self.facturas_cache:
            if texto and (texto not in factura.folio.lower() and texto not in factura.cliente.lower()):
                continue
            if estado_filtro != "TODOS" and factura.estado != estado_filtro:
                continue
            if usar_fechas and not (desde_str <= factura.fecha <= hasta_str):
                continue
            self.facturas_filtradas.append(factura)

        self._refrescar_tabla_facturas(factura_id_objetivo)
    def _refrescar_tabla_facturas(self, factura_id_objetivo: int | None = None) -> None:
        self.tabla_facturas.setRowCount(len(self.facturas_filtradas))

        total_pagado = 0.0
        total_pendiente = 0.0
        fuente_negrita = QFont()
        fuente_negrita.setBold(True)
        fila_a_seleccionar = 0

        for row, factura in enumerate(self.facturas_filtradas):
            if factura_id_objetivo is not None and factura.id == factura_id_objetivo:
                fila_a_seleccionar = row

            item_folio = QTableWidgetItem(factura.folio)
            item_folio.setFont(fuente_negrita)
            self.tabla_facturas.setItem(row, 0, item_folio)

            self.tabla_facturas.setItem(row, 1, QTableWidgetItem(factura.cliente))

            item_fecha = QTableWidgetItem(factura.fecha)
            item_fecha.setTextAlignment(Qt.AlignCenter)
            self.tabla_facturas.setItem(row, 2, item_fecha)

            item_total = QTableWidgetItem(f"${factura.total:,.2f}")
            item_total.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tabla_facturas.setItem(row, 3, item_total)

            item_estado = QTableWidgetItem(factura.estado)
            item_estado.setTextAlignment(Qt.AlignCenter)
            item_estado.setFont(fuente_negrita)

            if factura.estado == "PAGADA":
                item_estado.setForeground(QColor("#4cd964"))
                total_pagado += factura.total
            elif factura.estado == "PENDIENTE":
                item_estado.setForeground(QColor("#f0ad4e"))
                total_pendiente += factura.total
            else:
                item_estado.setForeground(QColor("#ff6b6b"))

            self.tabla_facturas.setItem(row, 4, item_estado)

        self.lbl_conteo.setText(f"Mostrando: {len(self.facturas_filtradas)} factura(s)")
        self.lbl_total_pagado.setText(f"Pagado: ${total_pagado:,.2f}")
        self.lbl_total_pendiente.setText(f"Pendiente: ${total_pendiente:,.2f}")

        if self.facturas_filtradas:
            self.tabla_facturas.selectRow(fila_a_seleccionar)
            # Forzamos sincronización de detalles y botones aunque el índice de fila no haya cambiado
            self._al_seleccionar_factura()
        else:
            self.tabla_detalles.setRowCount(0)
            self._actualizar_estado_botones(None)
    def _al_seleccionar_factura(self) -> None:
        factura = self._obtener_factura_seleccionada(mostrar_aviso=False)
        self._actualizar_estado_botones(factura)

        if not factura:
            self.tabla_detalles.setRowCount(0)
            return

        self.tabla_detalles.setRowCount(len(factura.detalles))
        for row, item in enumerate(factura.detalles):
            self.tabla_detalles.setItem(row, 0, QTableWidgetItem(item.producto))

            item_cant = QTableWidgetItem(str(item.cantidad))
            item_cant.setTextAlignment(Qt.AlignCenter)
            self.tabla_detalles.setItem(row, 1, item_cant)

            item_precio = QTableWidgetItem(f"${item.precio_unitario:,.2f}")
            item_precio.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tabla_detalles.setItem(row, 2, item_precio)

            item_sub = QTableWidgetItem(f"${item.subtotal:,.2f}")
            item_sub.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tabla_detalles.setItem(row, 3, item_sub)

    def _actualizar_estado_botones(self, factura: Factura | None) -> None:
        hay_seleccion = factura is not None
        self.btn_eliminar.setEnabled(hay_seleccion)
        self.btn_exportar_json.setEnabled(hay_seleccion)
        self.btn_exportar_xml.setEnabled(hay_seleccion)

        if not factura or factura.estado == "CANCELADA":
            self.btn_pagar.setEnabled(False)
            self.btn_pendiente.setEnabled(False)
            self.btn_cancelar.setEnabled(False)
        elif factura.estado == "PAGADA":
            self.btn_pagar.setEnabled(False)
            self.btn_pendiente.setEnabled(True)
            self.btn_cancelar.setEnabled(True)
        else:  # PENDIENTE
            self.btn_pagar.setEnabled(True)
            self.btn_pendiente.setEnabled(False)
            self.btn_cancelar.setEnabled(True)

    def _obtener_factura_seleccionada(self, mostrar_aviso: bool = True) -> Factura | None:
        fila = self.tabla_facturas.currentRow()
        if fila < 0 or fila >= len(self.facturas_filtradas):
            if mostrar_aviso:
                QMessageBox.warning(self, "Sin selección", "Selecciona primero una factura de la lista.")
            return None
        return self.facturas_filtradas[fila]

    def _nueva_factura(self) -> None:
        dialogo = NuevaFacturaDialog(
            factura_repo=self.factura_repo,
            usuario_id=self.usuario_actual.id,
            parent=self,
        )
        if dialogo.exec() and dialogo.factura_creada:
            self._cargar_datos_bd(dialogo.factura_creada.id)
            QMessageBox.information(
                self,
                "Factura creada",
                f"La factura {dialogo.factura_creada.folio} se registró correctamente.",
            )

    def _cambiar_estado_factura(self, nuevo_estado: str) -> None:
        factura = self._obtener_factura_seleccionada()
        if not factura or factura.id is None:
            return

        if self.factura_repo.cambiar_estado(factura.id, nuevo_estado):
            self._cargar_datos_bd()

    def _cancelar_factura(self) -> None:
        factura = self._obtener_factura_seleccionada()
        if not factura or factura.id is None:
            return

        respuesta = QMessageBox.question(
            self,
            "Confirmar cancelación",
            f"¿Estás seguro de cancelar la factura {factura.folio}?\n"
            "Esta acción no se puede deshacer.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if respuesta == QMessageBox.Yes:
            if self.factura_repo.cambiar_estado(factura.id, "CANCELADA"):
                self._cargar_datos_bd()

    def _eliminar_factura(self) -> None:
        factura = self._obtener_factura_seleccionada()
        if not factura or factura.id is None:
            return

        respuesta = QMessageBox.question(
            self,
            "Confirmar eliminación",
            f"¿Eliminar permanentemente la factura {factura.folio} de '{factura.cliente}'?\n"
            "El consecutivo de folios no se verá afectado.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if respuesta == QMessageBox.Yes:
            if self.factura_repo.eliminar(factura.id):
                self._cargar_datos_bd()

    def _exportar_factura(self, formato: str) -> None:
        factura = self._obtener_factura_seleccionada()
        if not factura:
            return

        ext = formato.lower()
        manejador: ManejadorArchivoFactura = ManejadorJSON() if ext == "json" else ManejadorXML()

        ruta, _ = QFileDialog.getSaveFileName(
            self,
            f"Exportar factura como {formato}",
            f"{factura.folio}.{ext}",
            f"Archivos {formato} (*.{ext})",
        )
        if not ruta:
            return

        try:
            manejador.exportar(factura, ruta)
            QMessageBox.information(
                self,
                "Exportación exitosa",
                f"Factura {factura.folio} exportada correctamente en:\n{ruta}",
            )
        except OSError as e:
            QMessageBox.critical(self, "Error al exportar", f"No se pudo guardar el archivo:\n{e}")

    def _importar_factura(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Importar factura desde JSON o XML",
            "",
            "Archivos de Factura (*.json *.xml)",
        )
        if not ruta:
            return

        manejador: ManejadorArchivoFactura = (
            ManejadorXML() if ruta.lower().endswith(".xml") else ManejadorJSON()
        )

        try:
            factura = manejador.importar(ruta)
            factura.usuario_id = self.usuario_actual.id

            try:
                self.factura_repo.guardar(factura)
            except ValueError as err_folio:
                # Si el folio importado ya existe en SQLite, ofrecemos asignarle uno nuevo
                respuesta = QMessageBox.question(
                    self,
                    "Folio duplicado",
                    f"{err_folio}\n\n¿Deseas importarla asignándole el siguiente folio automático disponible?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.Yes,
                )
                if respuesta != QMessageBox.Yes:
                    return
                anio = datetime.strptime(factura.fecha, "%Y-%m-%d").year
                self.factura_repo.guardar_con_folio_automatico(factura, anio)

            self._cargar_datos_bd(factura.id)
            QMessageBox.information(
                self,
                "Importación exitosa",
                f"Factura {factura.folio} ({factura.cliente}) importada correctamente.",
            )
        except ValueError as e:
            QMessageBox.warning(self, "Archivo inválido", str(e))

    def _cerrar_sesion(self) -> None:
        self.cerrar_sesion_solicitada = True
        self.close()