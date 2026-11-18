import json
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from models import Factura, DetalleFactura


class ManejadorArchivoFactura(ABC):
    """Interfaz base abstracta para exportar e importar facturas (Principios OCP y LSP)."""

    @abstractmethod
    def exportar(self, factura: Factura, ruta_archivo: str) -> None:
        pass

    @abstractmethod
    def importar(self, ruta_archivo: str) -> Factura:
        pass


class ManejadorJSON(ManejadorArchivoFactura):
    """Gestiona la serialización y deserialización de facturas en formato JSON."""

    def exportar(self, factura: Factura, ruta_archivo: str) -> None:
        datos = {
            "folio": factura.folio,
            "cliente": factura.cliente,
            "fecha": factura.fecha,
            "estado": factura.estado,
            "detalle": [
                {
                    "producto": item.producto,
                    "cantidad": item.cantidad,
                    "precio_unitario": item.precio_unitario,
                    "subtotal": item.subtotal,
                }
                for item in factura.detalles
            ],
            "total": factura.total,
        }

        with open(ruta_archivo, mode="w", encoding="utf-8") as archivo:
            json.dump(datos, archivo, indent=4, ensure_ascii=False)

    def importar(self, ruta_archivo: str) -> Factura:
        try:
            with open(ruta_archivo, mode="r", encoding="utf-8") as archivo:
                datos = json.load(archivo)
        except json.JSONDecodeError:
            raise ValueError("El archivo seleccionado no tiene un formato JSON válido.")
        except OSError as e: 
            raise ValueError(f"No se pudo abrir el archivo: {e}")
        
        if not isinstance(datos, dict):
            raise ValueError("La estructura raíz del JSON debe ser un objeto.")

        for campo in ("folio", "cliente", "fecha", "detalle"):
            if campo not in datos:
                raise ValueError(f"Falta el campo obligatorio '{campo}' en el JSON.")

        if not isinstance(datos["detalle"], list) or len(datos["detalle"]) == 0:
            raise ValueError("El campo 'detalle' debe ser una lista con al menos un producto.")

        detalles = []
        for idx, item in enumerate(datos["detalle"], start=1):
            if not isinstance(item, dict):
                raise ValueError(f"El producto #{idx} en 'detalle' no es un objeto válido.")
            for campo_item in ("producto", "cantidad", "precio_unitario"):
                if campo_item not in item:
                    raise ValueError(f"Falta el campo '{campo_item}' en el producto #{idx}.")
        
            detalles.append(
            DetalleFactura(
                producto=item["producto"],
                cantidad=item["cantidad"],
                precio_unitario=item["precio_unitario"],
            )
        )

        return Factura(
            folio=datos["folio"],
            cliente=datos["cliente"],
            fecha=datos["fecha"],
            estado=datos.get("estado", "PENDIENTE"),
            detalles=detalles,
        )


class ManejadorXML(ManejadorArchivoFactura):
    """Gestiona la serialización y deserialización de facturas en formato XML."""

    def exportar(self, factura: Factura, ruta_archivo: str) -> None:
        raiz = ET.Element("factura", folio=factura.folio)

        ET.SubElement(raiz, "cliente").text = factura.cliente
        ET.SubElement(raiz, "fecha").text = factura.fecha
        ET.SubElement(raiz, "estado").text = factura.estado

        detalle_el = ET.SubElement(raiz, "detalle")
        for item in factura.detalles:
            item_el = ET.SubElement(detalle_el, "item")
            ET.SubElement(item_el, "producto").text = item.producto
            ET.SubElement(item_el, "cantidad").text = str(item.cantidad)
            ET.SubElement(item_el, "precio_unitario").text = f"{item.precio_unitario:.2f}"
            ET.SubElement(item_el, "subtotal").text = f"{item.subtotal:.2f}"

        ET.SubElement(raiz, "total").text = f"{factura.total:.2f}"

        arbol = ET.ElementTree(raiz)
        ET.indent(arbol, space="  ", level=0)
        arbol.write(ruta_archivo, encoding="utf-8", xml_declaration=True)

    def importar(self, ruta_archivo: str) -> Factura:
        try:
            arbol = ET.parse(ruta_archivo)
            raiz = arbol.getroot()
        except ET.ParseError:
            raise ValueError("El archivo seleccionado no tiene un formato XML válido.")
        except OSError as e:
            raise ValueError(f"No se pudo leer el archivo: {e}")

        if raiz.tag != "factura" or "folio" not in raiz.attrib:
            raise ValueError("El XML no corresponde a una estructura de factura válida.")

        folio = raiz.attrib["folio"]
        cliente = raiz.findtext("cliente")
        fecha = raiz.findtext("fecha")
        estado = raiz.findtext("estado") or "PENDIENTE"

        if not cliente or not fecha:
            raise ValueError("El XML debe contener las etiquetas <cliente> y <fecha>.")

        detalle_nodo = raiz.find("detalle")
        if detalle_nodo is None:
            raise ValueError("El XML no contiene la sección <detalle>.")

        items_xml = detalle_nodo.findall("item")
        if not items_xml:
            raise ValueError("La sección <detalle> del XML debe tener al menos un <item>.")

        detalles = []
        for idx, item_el in enumerate(items_xml, start=1):
            producto = item_el.findtext("producto")
            cantidad = item_el.findtext("cantidad")
            precio = item_el.findtext("precio_unitario")

            if producto is None or cantidad is None or precio is None:
                raise ValueError(f"El <item> #{idx} del XML tiene etiquetas incompletas.")

            detalles.append(
                DetalleFactura(
                    producto=producto,
                    cantidad=cantidad,
                    precio_unitario=precio,
                )
            )

        return Factura(
            folio=folio,
            cliente=cliente,
            fecha=fecha,
            estado=estado,
            detalles=detalles,
        )