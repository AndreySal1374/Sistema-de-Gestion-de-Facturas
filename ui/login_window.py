from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QCheckBox,
    QTabWidget,
    QWidget,
    QMessageBox,
)
from PySide6.QtCore import Qt
from models import Usuario
from database import UsuarioRepository


class LoginWindow(QDialog):
    """Ventana modal de inicio de sesión y registro de usuarios."""

    def __init__(self, usuario_repo: UsuarioRepository, parent=None) -> None:
        super().__init__(parent)
        self.usuario_repo = usuario_repo
        self.usuario_autenticado: Usuario | None = None

        self.setWindowTitle("Gestor de Facturas - Acceso")
        self.setFixedSize(420, 470)  # Más alto para que los botones y mensajes respiren bien
        self._construir_interfaz()

    def _construir_interfaz(self) -> None:
        layout_principal = QVBoxLayout(self)
        layout_principal.setSpacing(12)
        layout_principal.setContentsMargins(24, 20, 24, 20)

        titulo = QLabel("Sistema de Facturación")
        titulo.setAlignment(Qt.AlignCenter)
        titulo.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout_principal.addWidget(titulo)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._crear_tab_login(), "Iniciar Sesión")
        self.tabs.addTab(self._crear_tab_registro(), "Crear Cuenta")
        self.tabs.currentChanged.connect(self._limpiar_mensajes)
        layout_principal.addWidget(self.tabs)

    def _crear_tab_login(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)
        layout.setContentsMargins(18, 18, 18, 18)

        layout.addWidget(QLabel("Usuario:"))
        self.login_usuario = QLineEdit()
        self.login_usuario.setPlaceholderText("Ej. admin")
        layout.addWidget(self.login_usuario)

        layout.addWidget(QLabel("Contraseña:"))
        self.login_password = QLineEdit()
        self.login_password.setEchoMode(QLineEdit.Password)
        self.login_password.setPlaceholderText("••••••••")
        layout.addWidget(self.login_password)

        self.chk_ver_login = QCheckBox("Mostrar contraseña")
        self.chk_ver_login.toggled.connect(
            lambda checked: self._alternar_visibilidad([self.login_password], checked)
        )
        layout.addWidget(self.chk_ver_login)

        self.lbl_error_login = QLabel("")
        self.lbl_error_login.setStyleSheet("color: #ff6b6b; font-size: 12px; font-weight: bold;")
        self.lbl_error_login.setWordWrap(True)
        self.lbl_error_login.setMinimumHeight(24)
        layout.addWidget(self.lbl_error_login)

        layout.addStretch()

        self.btn_ingresar = QPushButton("Iniciar sesión")
        self.btn_ingresar.setAutoDefault(False)
        self.btn_ingresar.setMinimumHeight(36)
        self.btn_ingresar.setStyleSheet("font-weight: bold;")
        layout.addWidget(self.btn_ingresar)

        # textEdited solo se dispara cuando el usuario teclea (no cuando el código hace .clear())
        self.login_usuario.returnPressed.connect(self.login_password.setFocus)
        self.login_password.returnPressed.connect(self._iniciar_sesion)
        self.login_usuario.textEdited.connect(lambda: self.lbl_error_login.clear())
        self.login_password.textEdited.connect(lambda: self.lbl_error_login.clear())
        self.btn_ingresar.clicked.connect(self._iniciar_sesion)

        return tab

    def _crear_tab_registro(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(8)
        layout.setContentsMargins(18, 16, 18, 18)

        layout.addWidget(QLabel("Nuevo usuario:"))
        self.reg_usuario = QLineEdit()
        self.reg_usuario.setPlaceholderText("Elige un nombre de usuario")
        layout.addWidget(self.reg_usuario)

        layout.addWidget(QLabel("Contraseña:"))
        self.reg_password = QLineEdit()
        self.reg_password.setEchoMode(QLineEdit.Password)
        self.reg_password.setPlaceholderText("Mínimo 4 caracteres")
        layout.addWidget(self.reg_password)

        layout.addWidget(QLabel("Confirmar contraseña:"))
        self.reg_confirmar = QLineEdit()
        self.reg_confirmar.setEchoMode(QLineEdit.Password)
        self.reg_confirmar.setPlaceholderText("Repite la contraseña")
        layout.addWidget(self.reg_confirmar)

        self.chk_ver_reg = QCheckBox("Mostrar contraseñas")
        self.chk_ver_reg.toggled.connect(
            lambda checked: self._alternar_visibilidad([self.reg_password, self.reg_confirmar], checked)
        )
        layout.addWidget(self.chk_ver_reg)

        self.lbl_error_reg = QLabel("")
        self.lbl_error_reg.setStyleSheet("color: #ff6b6b; font-size: 12px; font-weight: bold;")
        self.lbl_error_reg.setWordWrap(True)
        self.lbl_error_reg.setMinimumHeight(24)
        layout.addWidget(self.lbl_error_reg)

        layout.addStretch()

        self.btn_registrar = QPushButton("Registrar cuenta")
        self.btn_registrar.setAutoDefault(False)
        self.btn_registrar.setMinimumHeight(36)
        self.btn_registrar.setStyleSheet("font-weight: bold;")
        layout.addWidget(self.btn_registrar)

        self.reg_usuario.returnPressed.connect(self.reg_password.setFocus)
        self.reg_password.returnPressed.connect(self.reg_confirmar.setFocus)
        self.reg_confirmar.returnPressed.connect(self._registrar_usuario)

        for campo in (self.reg_usuario, self.reg_password, self.reg_confirmar):
            campo.textEdited.connect(lambda: self.lbl_error_reg.clear())

        self.btn_registrar.clicked.connect(self._registrar_usuario)

        return tab

    @staticmethod
    def _alternar_visibilidad(campos: list[QLineEdit], mostrar: bool) -> None:
        modo = QLineEdit.Normal if mostrar else QLineEdit.Password
        for campo in campos:
            campo.setEchoMode(modo)

    def _limpiar_mensajes(self) -> None:
        self.lbl_error_login.clear()
        self.lbl_error_reg.clear()

    def _iniciar_sesion(self) -> None:
        username = self.login_usuario.text().strip()
        password = self.login_password.text()

        if not username:
            self.lbl_error_login.setText("Ingresa tu nombre de usuario.")
            self.login_usuario.setFocus()
            return

        if not password:
            self.lbl_error_login.setText("Ingresa tu contraseña.")
            self.login_password.setFocus()
            return

        if not self.usuario_repo.existe_usuario(username):
            self.lbl_error_login.setText(f"El usuario '{username}' no existe.")
            self.login_password.clear()
            self.login_usuario.setFocus()
            return

        usuario = self.usuario_repo.autenticar(username, password)
        if usuario:
            self.usuario_autenticado = usuario
            self.accept()
        else:
            self.lbl_error_login.setText("Contraseña incorrecta. Intenta de nuevo.")
            self.login_password.clear()
            self.login_password.setFocus()

    def _registrar_usuario(self) -> None:
        username = self.reg_usuario.text().strip()
        password = self.reg_password.text()
        confirmar = self.reg_confirmar.text()

        if not username or not password or not confirmar:
            self.lbl_error_reg.setText("Completa todos los campos para registrarte.")
            return

        if len(password) < 4:
            self.lbl_error_reg.setText("La contraseña debe tener al menos 4 caracteres.")
            self.reg_password.setFocus()
            return

        if password != confirmar:
            self.lbl_error_reg.setText("Las contraseñas no coinciden. Verifica e intenta de nuevo.")
            self.reg_confirmar.clear()
            self.reg_confirmar.setFocus()
            return

        try:
            nuevo = self.usuario_repo.registrar(username, password)
            QMessageBox.information(
                self,
                "Registro exitoso",
                f"Cuenta '{nuevo.username}' creada correctamente. Ya puedes iniciar sesión.",
            )
            self.reg_usuario.clear()
            self.reg_password.clear()
            self.reg_confirmar.clear()
            self.tabs.setCurrentIndex(0)
            self.login_usuario.setFocus()
        except ValueError as e:
            self.lbl_error_reg.setText(str(e))
            self.reg_usuario.setFocus()