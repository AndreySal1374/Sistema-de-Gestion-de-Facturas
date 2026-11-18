from dataclasses import dataclass, field
from typing import List, Optional
from datetime import date

ESTADOS_VALIDOS = {"PAGADA", "CANCELADA", "PENDIENTE"}

@dataclass
class Usuario:
    username: str
    password_hash: str
    id: Optional[int] = None

    def __post_init__(self) -> None:
        self.username = self.username.strip()
        if not self.username:
            raise ValueError("El nombre de usuario no puede estar vacío.")


@dataclass
class DetalleFactura:
    producto: str
    cantidad: int
    precio_unitario: float
    id: Optional[int] = None

    def __post_init__(self) -> None:
        self.producto = str(self.producto).strip()
        if not self.producto:
            raise ValueError("El nombre del producto no puede estar vacío.")

        try:
            self.cantidad = int(self.cantidad)
            self.precio_unitario = round(float(self.precio_unitario), 2)
        except (ValueError, TypeError):
            raise ValueError("La cantidad debe ser entero y el precio debe ser numérico.")

        if self.cantidad <= 0:
            raise ValueError("La cantidad debe ser mayor a cero.")
        if self.precio_unitario < 0:
            raise ValueError("El precio unitario no puede ser negativo.")
    @property
    def subtotal(self) -> float:
        return round(self.cantidad * self.precio_unitario, 2)


@dataclass
class Factura:
    folio: str
    cliente: str
    fecha: str = field(default_factory=lambda: date.today().isoformat())
    detalles: List[DetalleFactura] = field(default_factory=list)
    usuario_id: Optional[int] = None
    estado: str = "PENDIENTE"
    id: Optional[int] = None

    def __post_init__(self) -> None:
        self.folio = str(self.folio).strip()
        self.cliente = str(self.cliente).strip()
        self.fecha = str(self.fecha).strip()
        self.estado = str(self.estado).strip().upper()

        if not self.folio:
            raise ValueError("El folio de la factura es obligatorio.")
        if not self.cliente:
            raise ValueError("El nombre del cliente es obligatorio.")
        if self.estado not in ESTADOS_VALIDOS:
            raise ValueError(f"El estado '{self.estado}' no es válido. Debe ser uno de {ESTADOS_VALIDOS}.")

        # Validar que la fecha tenga formato válido YYYY-MM-DD
        try:
            date.fromisoformat(self.fecha)
        except ValueError:
            raise ValueError(f"La fecha '{self.fecha}' debe tener el formato AAAA-MM-DD.")
        
    def agregar_detalle(self, nuevo_detalle: DetalleFactura) -> None:
        """Agrega un producto o acumula su cantidad si ya existe al mismo precio."""
        for item in self.detalles:
            if (
                item.producto.lower() == nuevo_detalle.producto.lower()
                and item.precio_unitario == nuevo_detalle.precio_unitario
            ):
                item.cantidad += nuevo_detalle.cantidad
                return
        self.detalles.append(nuevo_detalle)

    def eliminar_detalle(self, indice: int) -> None:
        if 0 <= indice < len(self.detalles):
            self.detalles.pop(indice)

    @property
    def total(self) -> float:
        return round(sum(item.subtotal for item in self.detalles), 2)