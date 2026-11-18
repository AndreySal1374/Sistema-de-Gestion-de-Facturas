import sqlite3
import hashlib
from contextlib import contextmanager
from typing import Generator, List, Optional
from models import Usuario, Factura, DetalleFactura, ESTADOS_VALIDOS


class DatabaseConnection:
    """Gestiona la conexión segura y la inicialización del esquema SQLite."""

    def __init__(self, db_path: str = "facturas.db") -> None:
        self.db_path = db_path
        self.inicializar_esquema()

    @contextmanager
    def obtener_conexion(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager que garantiza commit, rollback en error y cierre de conexión."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def inicializar_esquema(self) -> None:
        with self.obtener_conexion() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS usuarios (
                    id INTEGER PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS secuencia_folios (
                    periodo INTEGER PRIMARY KEY,
                    ultimo_numero INTEGER NOT NULL DEFAULT 0 CHECK (ultimo_numero >= 0)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS facturas (
                    id INTEGER PRIMARY KEY,
                    folio TEXT UNIQUE NOT NULL,
                    cliente TEXT NOT NULL,
                    fecha TEXT NOT NULL,
                    total REAL NOT NULL CHECK (total >= 0),
                    estado TEXT NOT NULL DEFAULT 'PENDIENTE' 
                        CHECK (estado IN ('PAGADA', 'CANCELADA', 'PENDIENTE')),
                    usuario_id INTEGER,
                    FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS detalle_factura (
                    id INTEGER PRIMARY KEY,
                    factura_id INTEGER NOT NULL,
                    producto TEXT NOT NULL,
                    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
                    precio_unitario REAL NOT NULL CHECK (precio_unitario >= 0),
                    subtotal REAL NOT NULL CHECK (subtotal >= 0),
                    FOREIGN KEY (factura_id) REFERENCES facturas(id) ON DELETE CASCADE
                )
            """)

            cursor.execute("SELECT COUNT(*) FROM usuarios")
            if cursor.fetchone()[0] == 0:
                admin_hash = UsuarioRepository.hashear_password("admin123")
                cursor.execute(
                    "INSERT INTO usuarios (username, password_hash) VALUES (?, ?)",
                    ("admin", admin_hash),
                )


class UsuarioRepository:
    """Responsable exclusivamente de la persistencia y autenticación de usuarios."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    @staticmethod
    def hashear_password(password: str) -> str:
        return hashlib.sha256(password.encode("utf-8")).hexdigest()

    def registrar(self, username: str, password: str) -> Usuario:
        username = username.strip()
        if not username or not password:
            raise ValueError("Usuario y contraseña no pueden estar vacíos.")

        pwd_hash = self.hashear_password(password)
        try:
            with self.db.obtener_conexion() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO usuarios (username, password_hash) VALUES (?, ?)",
                    (username, pwd_hash),
                )
                return Usuario(id=cursor.lastrowid, username=username, password_hash=pwd_hash)
        except sqlite3.IntegrityError:
            raise ValueError(f"El usuario '{username}' ya está registrado.")

    def autenticar(self, username: str, password: str) -> Optional[Usuario]:
        pwd_hash = self.hashear_password(password)
        with self.db.obtener_conexion() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, username, password_hash FROM usuarios WHERE username = ? AND password_hash = ?",
                (username.strip(), pwd_hash),
            )
            fila = cursor.fetchone()
            if fila:
                return Usuario(
                    id=fila["id"],
                    username=fila["username"],
                    password_hash=fila["password_hash"],
                )
            return None
    def existe_usuario(self, username: str) -> bool:
        with self.db.obtener_conexion() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT 1 FROM usuarios WHERE username = ?",
                (username.strip(),),
            )
            return cursor.fetchone() is not None


class FacturaRepository:
    """Responsable exclusivamente de operaciones CRUD y estados de facturas."""

    def __init__(self, db: DatabaseConnection) -> None:
        self.db = db

    def generar_siguiente_folio(self, periodo: int) -> str:
        """Genera un folio único y persistente (ej. FAC-2026-000001)."""
        with self.db.obtener_conexion() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR IGNORE INTO secuencia_folios (periodo, ultimo_numero) VALUES (?, 0)",
                (periodo,),
            )
            cursor.execute(
                "UPDATE secuencia_folios SET ultimo_numero = ultimo_numero + 1 WHERE periodo = ?",
                (periodo,),
            )
            cursor.execute(
                "SELECT ultimo_numero FROM secuencia_folios WHERE periodo = ?",
                (periodo,),
            )
            siguiente = cursor.fetchone()["ultimo_numero"]
            return f"FAC-{periodo}-{siguiente:06d}"

    def obtener_siguiente_folio_preview(self, periodo: int) -> str:
        """Consulta el próximo folio disponible sin incrementar ni reservar la secuencia."""
        with self.db.obtener_conexion() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT ultimo_numero FROM secuencia_folios WHERE periodo = ?",
                (periodo,),
            )
            fila = cursor.fetchone()
            siguiente = (fila["ultimo_numero"] if fila else 0) + 1
            return f"FAC-{periodo}-{siguiente:06d}"

    def guardar_con_folio_automatico(self, factura: Factura, periodo: int) -> int:
        """Genera el folio definitivo y guarda factura + detalles en una sola transacción atómica."""
        if not factura.detalles:
            raise ValueError("No se puede guardar una factura sin productos.")

        with self.db.obtener_conexion() as conn:
            cursor = conn.cursor()

            # 1. Reservar e incrementar secuencia dentro de la misma transacción
            cursor.execute(
                "INSERT OR IGNORE INTO secuencia_folios (periodo, ultimo_numero) VALUES (?, 0)",
                (periodo,),
            )
            cursor.execute(
                "UPDATE secuencia_folios SET ultimo_numero = ultimo_numero + 1 WHERE periodo = ?",
                (periodo,),
            )
            cursor.execute(
                "SELECT ultimo_numero FROM secuencia_folios WHERE periodo = ?",
                (periodo,),
            )
            siguiente = cursor.fetchone()["ultimo_numero"]
            folio_definitivo = f"FAC-{periodo}-{siguiente:06d}"

            # 2. Insertar cabecera de factura
            cursor.execute(
                """
                INSERT INTO facturas (folio, cliente, fecha, total, estado, usuario_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    folio_definitivo,
                    factura.cliente,
                    factura.fecha,
                    factura.total,
                    factura.estado,
                    factura.usuario_id,
                ),
            )
            factura_id = cursor.lastrowid

            # 3. Insertar productos
            for item in factura.detalles:
                cursor.execute(
                    """
                    INSERT INTO detalle_factura (factura_id, producto, cantidad, precio_unitario, subtotal)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (factura_id, item.producto, item.cantidad, item.precio_unitario, item.subtotal),
                )

            factura.folio = folio_definitivo
            factura.id = factura_id
            return factura_id

    def guardar(self, factura: Factura) -> int:
        if not factura.detalles:
            raise ValueError("No se puede guardar una factura sin productos.")

        try:
            with self.db.obtener_conexion() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO facturas (folio, cliente, fecha, total, estado, usuario_id)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        factura.folio,
                        factura.cliente,
                        factura.fecha,
                        factura.total,
                        factura.estado,
                        factura.usuario_id,
                    ),
                )
                factura_id = cursor.lastrowid

                for item in factura.detalles:
                    cursor.execute(
                        """
                        INSERT INTO detalle_factura (factura_id, producto, cantidad, precio_unitario, subtotal)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (factura_id, item.producto, item.cantidad, item.precio_unitario, item.subtotal),
                    )

                factura.id = factura_id
                return factura_id
        except sqlite3.IntegrityError:
            raise ValueError(f"Ya existe una factura registrada con el folio '{factura.folio}'.")

    def cambiar_estado(self, factura_id: int, nuevo_estado: str) -> bool:
        """Actualiza el estado (PENDIENTE -> PAGADA o CANCELADA). No permite reactivar canceladas."""
        nuevo_estado = nuevo_estado.strip().upper()
        if nuevo_estado not in ESTADOS_VALIDOS:
            raise ValueError(f"Estado inválido: {nuevo_estado}")

        with self.db.obtener_conexion() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE facturas
                SET estado = ?
                WHERE id = ? AND estado != 'CANCELADA'
                """,
                (nuevo_estado, factura_id),
            )
            return cursor.rowcount > 0

    def eliminar(self, factura_id: int) -> bool:
        """Elimina físicamente la factura (y sus detalles por ON DELETE CASCADE) sin afectar secuencia_folios."""
        with self.db.obtener_conexion() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM facturas WHERE id = ?", (factura_id,))
            return cursor.rowcount > 0

    def listar_todas(self) -> List[Factura]:
        with self.db.obtener_conexion() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, folio, cliente, fecha, estado, usuario_id FROM facturas ORDER BY fecha DESC, id DESC"
            )
            filas = cursor.fetchall()
            return [self._construir_factura(cursor, fila) for fila in filas]

    def obtener_por_folio(self, folio: str) -> Optional[Factura]:
        with self.db.obtener_conexion() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, folio, cliente, fecha, estado, usuario_id FROM facturas WHERE folio = ?",
                (folio.strip(),),
            )
            fila = cursor.fetchone()
            if not fila:
                return None
            return self._construir_factura(cursor, fila)

    def _construir_factura(self, cursor: sqlite3.Cursor, fila: sqlite3.Row) -> Factura:
        cursor.execute(
            "SELECT id, producto, cantidad, precio_unitario FROM detalle_factura WHERE factura_id = ?",
            (fila["id"],),
        )
        detalles = [
            DetalleFactura(
                id=d["id"],
                producto=d["producto"],
                cantidad=d["cantidad"],
                precio_unitario=d["precio_unitario"],
            )
            for d in cursor.fetchall()
        ]
        return Factura(
            id=fila["id"],
            folio=fila["folio"],
            cliente=fila["cliente"],
            fecha=fila["fecha"],
            estado=fila["estado"],
            usuario_id=fila["usuario_id"],
            detalles=detalles,
        )