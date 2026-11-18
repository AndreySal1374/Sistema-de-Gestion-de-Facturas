from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QDoubleSpinBox,
    QComboBox,
    QDateEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QGroupBox,
    QInputDialog,
)
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtCore import Qt, QDate, QEvent
from models import Factura, DetalleFactura
from database import FacturaRepository


class NuevaFacturaDialog(QDialog):
    """Ventana modal para crear una nueva factura con productos dinámicos."""

    def __init__(
        self,
        factura_repo: FacturaRepository,
        usuario_id: int | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.factura_repo = factura_repo
        self.usuario_id = usuario_id
        self.detalles_temporales: list[DetalleFactura] = []
        self.factura_creada: Factura | None = None

        self.setWindowTitle("Nueva Factura")
        self.setMinimumSize(700, 560)
        self._construir_interfaz()
        self._cargar_folio_preview()

    def _construir_interfaz(self) -> None:
        layout_principal = QVBoxLayout(self)
        layout_principal.setSpacing(12)
        layout_principal.setContentsMargins(20, 18, 20, 18)

        # --- 1. Datos generales de la factura ---
        grupo_datos = QGroupBox("Datos de la Factura")
        grid_datos = QGridLayout(grupo_datos)
        grid_datos.setSpacing(10)

        grid_datos.addWidget(QLabel("Folio (vista previa):"), 0, 0)
        self.input_folio = QLineEdit()
        self.input_folio.setReadOnly(True)
        self.input_folio.setStyleSheet("font-weight: bold;")
        grid_datos.addWidget(self.input_folio, 0, 1)

        grid_datos.addWidget(QLabel("Fecha:"), 0, 2)
        self.input_fecha = QDateEdit()
        self.input_fecha.setCalendarPopup(True)
        self.input_fecha.setDisplayFormat("yyyy-MM-dd")
        self.input_fecha.setDate(QDate.currentDate())
        grid_datos.addWidget(self.input_fecha, 0, 3)

        grid_datos.addWidget(QLabel("Cliente:"), 1, 0)
        self.input_cliente = QLineEdit()
        self.input_cliente.setPlaceholderText("Nombre completo o razón social del cliente")
        grid_datos.addWidget(self.input_cliente, 1, 1)

        grid_datos.addWidget(QLabel("Estado:"), 1, 2)
        self.combo_estado = QComboBox()
        self.combo_estado.addItems(["PENDIENTE", "PAGADA"])
        grid_datos.addWidget(self.combo_estado, 1, 3)

        layout_principal.addWidget(grupo_datos)

        # --- 2. Captura rápida de productos ---
        grupo_productos = QGroupBox(
            "Agregar Productos (Doble clic en Producto, Cantidad o Precio para editar)"
        )
        layout_prod = QVBoxLayout(grupo_productos)
        layout_prod.setSpacing(8)

        fila_captura = QHBoxLayout()
        fila_captura.setSpacing(8)

        self.input_producto = QLineEdit()
        self.input_producto.setPlaceholderText("Descripción del producto o servicio")
        fila_captura.addWidget(self.input_producto, stretch=3)

        self.input_cantidad = QSpinBox()
        self.input_cantidad.setRange(1, 9999)
        self.input_cantidad.setValue(1)
        self.input_cantidad.setPrefix("Cant: ")
        fila_captura.addWidget(self.input_cantidad, stretch=1)

        self.input_precio = QDoubleSpinBox()
        self.input_precio.setRange(0.00, 999999.99)
        self.input_precio.setDecimals(2)
        self.input_precio.setPrefix("$ ")
        fila_captura.addWidget(self.input_precio, stretch=1)

        self.btn_agregar = QPushButton("Agregar")
        self.btn_agregar.setAutoDefault(False)
        self.btn_agregar.setStyleSheet("font-weight: bold; padding: 5px 12px;")
        fila_captura.addWidget(self.btn_agregar)

        layout_prod.addLayout(fila_captura)

        # Tabla dinámica de detalles
        self.tabla_detalles = QTableWidget(0, 4)
        self.tabla_detalles.setHorizontalHeaderLabels(
            ["Producto", "Cantidad", "Precio Unitario", "Subtotal"]
        )
        self.tabla_detalles.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabla_detalles.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla_detalles.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla_detalles.setEditTriggers(QAbstractItemView.NoEditTriggers)
        layout_prod.addWidget(self.tabla_detalles)

        fila_tabla_acciones = QHBoxLayout()
        self.btn_quitar = QPushButton("Quitar seleccionado (Supr)")
        self.btn_quitar.setAutoDefault(False)
        fila_tabla_acciones.addWidget(self.btn_quitar)

        fila_tabla_acciones.addStretch()

        self.lbl_total = QLabel("Total: $0.00")
        self.lbl_total.setStyleSheet("font-size: 16px; font-weight: bold;")
        fila_tabla_acciones.addWidget(self.lbl_total)

        layout_prod.addLayout(fila_tabla_acciones)
        layout_principal.addWidget(grupo_productos)

        # --- 3. Mensaje de error y botones finales ---
        self.lbl_error = QLabel("")
        self.lbl_error.setStyleSheet("color: #ff6b6b; font-size: 12px; font-weight: bold;")
        self.lbl_error.setMinimumHeight(20)
        layout_principal.addWidget(self.lbl_error)

        fila_botones = QHBoxLayout()
        fila_botones.addStretch()

        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setAutoDefault(False)
        self.btn_cancelar.setMinimumHeight(34)
        fila_botones.addWidget(self.btn_cancelar)

        self.btn_guardar = QPushButton("Guardar Factura")
        self.btn_guardar.setAutoDefault(False)
        self.btn_guardar.setMinimumHeight(34)
        self.btn_guardar.setStyleSheet("font-weight: bold; padding: 0 16px;")
        fila_botones.addWidget(self.btn_guardar)

        layout_principal.addLayout(fila_botones)

        # --- Conexiones y atajos de teclado ---
        # Comodidad: actualizar año del folio preview si cambia la fecha
        self.input_fecha.dateChanged.connect(self._cargar_folio_preview)

        # Cadena rápida con Enter: Producto -> Cantidad -> Precio -> Agregar
        self.input_producto.returnPressed.connect(self._enfocar_cantidad)
        self.input_cantidad.installEventFilter(self)
        self.input_precio.installEventFilter(self)

        # Edición con doble clic y borrado con tecla Supr
        # Donde se conectan las señales de la tabla:
        self.tabla_detalles.cellDoubleClicked.connect(self._editar_celda_fila)
        atajo_suprimir = QShortcut(QKeySequence(Qt.Key_Delete), self.tabla_detalles)
        atajo_suprimir.activated.connect(self._quitar_producto)

        self.btn_agregar.clicked.connect(self._agregar_producto)
        self.btn_quitar.clicked.connect(self._quitar_producto)
        self.btn_cancelar.clicked.connect(self.reject)
        self.btn_guardar.clicked.connect(self._guardar_factura)

        self.input_cliente.textEdited.connect(lambda: self.lbl_error.clear())
        self.input_producto.textEdited.connect(lambda: self.lbl_error.clear())

    def eventFilter(self, obj, event) -> bool:
        """Intercepta Enter en Cantidad y Precio para agilizar la captura sin usar el ratón."""
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if obj is self.input_cantidad:
                self.input_precio.setFocus()
                self.input_precio.selectAll()
                return True
            if obj is self.input_precio:
                self._agregar_producto()
                return True
        return super().eventFilter(obj, event)

    def _enfocar_cantidad(self) -> None:
        self.input_cantidad.setFocus()
        self.input_cantidad.selectAll()

    def _cargar_folio_preview(self) -> None:
        anio_seleccionado = self.input_fecha.date().year()
        folio_preview = self.factura_repo.obtener_siguiente_folio_preview(anio_seleccionado)
        self.input_folio.setText(folio_preview)

    def _agregar_producto(self) -> None:
        self.lbl_error.clear()
        nombre = self.input_producto.text().strip()
        cantidad = self.input_cantidad.value()
        precio = self.input_precio.value()

        try:
            nuevo_detalle = DetalleFactura(
                producto=nombre,
                cantidad=cantidad,
                precio_unitario=precio,
            )
        except ValueError as e:
            self.lbl_error.setText(str(e))
            self.input_producto.setFocus()
            return

        # Si ya existe el mismo producto con el mismo precio, sumamos su cantidad
        agrupado = False
        for i, existente in enumerate(self.detalles_temporales):
            if (
                existente.producto.lower() == nuevo_detalle.producto.lower()
                and existente.precio_unitario == nuevo_detalle.precio_unitario
            ):
                self.detalles_temporales[i] = DetalleFactura(
                    producto=existente.producto,
                    cantidad=existente.cantidad + nuevo_detalle.cantidad,
                    precio_unitario=existente.precio_unitario,
                )
                agrupado = True
                break

        if not agrupado:
            self.detalles_temporales.append(nuevo_detalle)

        self._refrescar_tabla()

        # Reiniciar controles para capturar el siguiente producto
        self.input_producto.clear()
        self.input_cantidad.setValue(1)
        self.input_precio.setValue(0.00)
        self.input_producto.setFocus()

    def _editar_celda_fila(self, row: int, column: int) -> None:
        """Edita el nombre (col 0), cantidad (col 1) o precio unitario (col 2) según la celda."""
        if row < 0 or row >= len(self.detalles_temporales):
            return

        self.lbl_error.clear()
        item_actual = self.detalles_temporales[row]
        nuevo_producto = item_actual.producto
        nueva_cant = item_actual.cantidad
        nuevo_precio = item_actual.precio_unitario
        hubo_cambio = False

        if column == 0:  # Columna: Producto
            texto, aceptado = QInputDialog.getText(
                self,
                "Editar Producto",
                "Nuevo nombre del producto o servicio:",
                text=item_actual.producto,
            )
            if aceptado:
                nuevo_producto = texto.strip()
                hubo_cambio = nuevo_producto != item_actual.producto

        elif column == 1:  # Columna: Cantidad
            valor, aceptado = QInputDialog.getInt(
                self,
                "Editar Cantidad",
                f"Nueva cantidad para '{item_actual.producto}':",
                value=item_actual.cantidad,
                minValue=1,
                maxValue=9999,
            )
            if aceptado:
                nueva_cant = valor
                hubo_cambio = nueva_cant != item_actual.cantidad

        elif column == 2:  # Columna: Precio Unitario
            valor, aceptado = QInputDialog.getDouble(
                self,
                "Editar Precio Unitario",
                f"Nuevo precio unitario ($) para '{item_actual.producto}':",
                value=item_actual.precio_unitario,
                minValue=0.00,
                maxValue=999999.99,
                decimals=2,
            )
            if aceptado:
                nuevo_precio = valor
                hubo_cambio = nuevo_precio != item_actual.precio_unitario

        else:  # Columna 3 (Subtotal): se calcula automáticamente
            return

        if not hubo_cambio:
            return

        try:
            # Validamos siempre a través del modelo de dominio
            self.detalles_temporales[row] = DetalleFactura(
                producto=nuevo_producto,
                cantidad=nueva_cant,
                precio_unitario=nuevo_precio,
            )
            self._refrescar_tabla()
        except ValueError as e:
            self.lbl_error.setText(str(e))

    def _quitar_producto(self) -> None:
        fila = self.tabla_detalles.currentRow()
        if fila < 0:
            self.lbl_error.setText("Selecciona un producto de la tabla para quitarlo.")
            return

        self.detalles_temporales.pop(fila)
        self._refrescar_tabla()

    def _refrescar_tabla(self) -> None:
        self.tabla_detalles.setRowCount(len(self.detalles_temporales))
        total = 0.0

        for row, item in enumerate(self.detalles_temporales):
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

            total += item.subtotal

        self.lbl_total.setText(f"Total: ${total:,.2f}")

    def _guardar_factura(self) -> None:
        self.lbl_error.clear()
        folio_preview = self.input_folio.text().strip()
        cliente = self.input_cliente.text().strip()
        fecha = self.input_fecha.date().toString("yyyy-MM-dd")
        anio_factura = self.input_fecha.date().year()
        estado = self.combo_estado.currentText()

        if not self.detalles_temporales:
            self.lbl_error.setText("Agrega al menos un producto antes de guardar la factura.")
            self.input_producto.setFocus()
            return

        try:
            # Única fuente de verdad: models.py valida cliente, fecha, estado y detalles
            factura = Factura(
                folio=folio_preview,
                cliente=cliente,
                fecha=fecha,
                estado=estado,
                usuario_id=self.usuario_id,
                detalles=list(self.detalles_temporales),
            )
            # Persistencia atómica: genera el folio definitivo y guarda en una sola transacción
            self.factura_repo.guardar_con_folio_automatico(factura, anio_factura)
            self.factura_creada = factura
            self.accept()
        except ValueError as e:
            self.lbl_error.setText(str(e))
            self.input_cliente.setFocus()