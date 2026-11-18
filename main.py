import sys
from PySide6.QtWidgets import QApplication, QDialog
from database import DatabaseConnection, UsuarioRepository, FacturaRepository
from ui.login_window import LoginWindow
from ui.main_window import MainWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Gestor de Facturas")

    db = DatabaseConnection("facturas.db")
    usuario_repo = UsuarioRepository(db)
    factura_repo = FacturaRepository(db)

    while True:
        login = LoginWindow(usuario_repo)
        if login.exec() != QDialog.Accepted or not login.usuario_autenticado:
            break

        ventana_principal = MainWindow(factura_repo, login.usuario_autenticado)
        ventana_principal.show()
        app.exec()

        # Si el usuario cerró la ventana con la X, salimos; si pulsó "Cerrar sesión", volvemos al login
        if not ventana_principal.cerrar_sesion_solicitada:
            break


if __name__ == "__main__":
    main()