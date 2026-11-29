"""t-10/st-51: lógica del worker que vacía la bandeja de salida.

El comando ``procesar_notificaciones`` solo repite ``procesar_lote()`` cada 5 s.
Aquí vive todo lo demás para poder probarlo sin bucles ni sleeps.

t-10/st-52: ``manejar_fallo()`` reintenta hasta 3 fallos, respalda WhatsApp por correo al
tercero y ``procesar()`` descarta los códigos vencidos antes de enviar.

Punto de extensión pendiente:
- ``antes_de_enviar()``  -> t-11/st-57: límite diario por canal (cambio de canal o espera).
"""
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db import transaction
from django.template import TemplateDoesNotExist
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.module_loading import import_string

from notificaciones.models import CanalNotificacion, Notificacion
from notificaciones.plantillas import ALIAS_PLANTILLAS, PLANTILLAS_CORREO, renderizar_plantilla_correo

logger = logging.getLogger("svc.notificaciones")

TAMANO_LOTE = 20
INTERVALO_SEGUNDOS = 5
LARGO_MAXIMO_ERROR = 500
MAX_INTENTOS = 3  # fallos en total; sin espera, se reintenta en el siguiente ciclo de 5 s

# Función de T-07 (st-35/st-36) que devuelve el canal de envío. Recibe el canal de cada
# notificación (obtener_canal(notificacion.canal)), así cada una sale por el suyo.
RESOLVER_CANAL = "notificaciones.services.obtener_canal"
ASUNTO_POR_DEFECTO = "Aviso de tu cuenta"


@dataclass
class Resultado:
    enviadas: int = 0
    fallidas: int = 0
    pospuestas: int = 0

    @property
    def total(self) -> int:
        return self.enviadas + self.fallidas + self.pospuestas


def cargar_resolver(ruta: str = RESOLVER_CANAL):
    """Importa la función que entrega el canal. Falla en voz alta si st-35 todavía no está."""
    return import_string(ruta)


def tomar_pendientes(tamano: int = TAMANO_LOTE) -> list[Notificacion]:
    """Bloquea hasta ``tamano`` pendientes, las más viejas primero.

    ``skip_locked`` hace que otro worker se salte las filas que este ya tomó, así dos
    workers nunca envían la misma. ``of=("self",)`` bloquea solo la notificación, no al
    usuario que trae ``select_related``. Debe llamarse dentro de ``transaction.atomic()``.
    """
    return list(
        Notificacion.objects.select_for_update(skip_locked=True, of=("self",))
        .select_related("destinatario")
        .filter(estado=Notificacion.ESTADO_PENDIENTE)
        .order_by("creado_en", "id")[:tamano]
    )


def destino_de(notificacion: Notificacion) -> str:
    usuario = notificacion.destinatario
    if notificacion.canal == CanalNotificacion.WHATSAPP:
        return usuario.telefono or ""
    return usuario.email


def armar_mensaje(notificacion: Notificacion) -> tuple[str, str, str | None]:
    """Devuelve (asunto, texto, html) con esta cadena de respaldo:

    1. plantilla de correo del mapa (con alias) -> asunto, texto y html;
    2. ``notificaciones/<plantilla>.txt`` -> html None;
    3. ``contexto["texto"]`` -> html None;
    4. si nada aplica, TemplateDoesNotExist (nunca se manda el contexto crudo, lleva códigos).
    """
    contexto = notificacion.contexto or {}
    plantilla = notificacion.plantilla
    if ALIAS_PLANTILLAS.get(plantilla, plantilla) in PLANTILLAS_CORREO:
        return renderizar_plantilla_correo(plantilla, contexto)
    asunto = contexto.get("asunto") or ASUNTO_POR_DEFECTO
    try:
        texto = render_to_string(f"notificaciones/{plantilla}.txt", contexto)
    except TemplateDoesNotExist:
        if contexto.get("texto"):
            return asunto, contexto["texto"], None
        raise
    return asunto, texto.strip(), None


def antes_de_enviar(notificacion: Notificacion) -> bool:
    """Punto de st-57. True = enviar ahora; False = dejarla pendiente para otro ciclo.

    st-57 puede además cambiar ``notificacion.canal`` (WhatsApp al límite -> correo).
    """
    return True


def limpiar_error(notificacion: Notificacion, exc: Exception) -> str:
    """Texto del error para guardar, sin el código aunque el proveedor lo repita (T-07)."""
    texto = f"{exc.__class__.__name__}: {exc}"
    for clave, valor in (notificacion.contexto or {}).items():
        if "codigo" in clave.lower() and valor:
            texto = texto.replace(str(valor), "***")
    return texto[:LARGO_MAXIMO_ERROR]


def codigo_vencido(notificacion: Notificacion, ahora: datetime | None = None) -> bool:
    """True si lleva ``codigo`` y ``minutos`` y ya pasó creado_en + minutos.

    Un ``minutos`` ausente, None o no numérico se trata como sin vencimiento (nunca truena).
    """
    contexto = notificacion.contexto or {}
    if not contexto.get("codigo"):
        return False
    ahora = ahora or timezone.now()
    try:  # nan/inf parsean como float pero timedelta los rechaza: también sin vencimiento
        return ahora > notificacion.creado_en + timedelta(minutes=float(contexto["minutos"]))
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def crear_respaldo_por_correo(notificacion: Notificacion) -> Notificacion:
    """Copia pendiente por correo (misma plantilla y contexto) con el creado_en original."""
    copia = Notificacion.objects.create(
        destinatario=notificacion.destinatario,
        canal=CanalNotificacion.CORREO,
        plantilla=notificacion.plantilla,
        contexto=notificacion.contexto,
    )
    # auto_now_add ignora creado_en al crear; el update lo fija para conservar el orden y el vencimiento.
    Notificacion.objects.filter(pk=copia.pk).update(creado_en=notificacion.creado_en)
    copia.creado_en = notificacion.creado_en
    return copia


def marcar_fallida(notificacion: Notificacion, error: str) -> None:
    """Fallo definitivo: guarda el error y vacía el contexto, que lleva el código."""
    notificacion.estado = Notificacion.ESTADO_FALLIDA
    notificacion.error = error
    notificacion.contexto = {}
    notificacion.save(update_fields=["estado", "error", "contexto", "intentos", "actualizado_en"])


def manejar_fallo(notificacion: Notificacion, exc: Exception) -> None:
    """Suma un intento; pendiente hasta MAX_INTENTOS fallos, luego fallida (y respaldo si WhatsApp)."""
    error = limpiar_error(notificacion, exc)  # antes de vaciar el contexto
    notificacion.intentos += 1
    if notificacion.intentos < MAX_INTENTOS:
        notificacion.error = error
        notificacion.save(update_fields=["intentos", "error", "actualizado_en"])
        return
    contexto = notificacion.contexto
    try:
        with transaction.atomic():  # savepoint: copia y marca fallida son todo o nada
            if notificacion.canal == CanalNotificacion.WHATSAPP and not codigo_vencido(notificacion):
                crear_respaldo_por_correo(notificacion)
            marcar_fallida(notificacion, error)
    except Exception as exc_respaldo:
        # Sin perder el mensaje: queda pendiente (con el contexto) y se reintenta el cierre en el
        # siguiente ciclo; el resto del lote sigue.
        logger.error(
            "No se pudo cerrar la notificación %s tras %s fallos: %s",
            notificacion.pk, notificacion.intentos, exc_respaldo.__class__.__name__,
        )
        notificacion.estado = Notificacion.ESTADO_PENDIENTE
        notificacion.contexto = contexto
        notificacion.error = error
        notificacion.save(update_fields=["estado", "error", "contexto", "intentos", "actualizado_en"])


def marcar_enviada(notificacion: Notificacion) -> None:
    """Marca como enviada y vacía el contexto, que lleva el código (regla de T-07)."""
    notificacion.estado = Notificacion.ESTADO_ENVIADA
    notificacion.error = ""
    notificacion.contexto = {}
    notificacion.save(update_fields=["estado", "error", "contexto", "actualizado_en"])


def procesar(notificacion: Notificacion, obtener_canal) -> str:
    """Envía una notificación ya bloqueada. Devuelve 'enviada', 'fallida' o 'pospuesta'."""
    if codigo_vencido(notificacion):
        marcar_fallida(notificacion, "Código vencido: no se envió")
        return "fallida"
    if not antes_de_enviar(notificacion):
        return "pospuesta"
    try:
        # Savepoint: si algo falla aquí, el resto del lote sigue con la transacción sana.
        with transaction.atomic():
            asunto, texto, html = armar_mensaje(notificacion)
            canal = obtener_canal(notificacion.canal)
            canal.enviar(destino_de(notificacion), asunto, texto, html)
            marcar_enviada(notificacion)
    except Exception as exc:  # cualquier fallo de una notificación no debe tumbar al worker
        logger.warning(
            "No se pudo enviar la notificación %s por %s: %s",
            notificacion.pk, notificacion.canal, exc.__class__.__name__,
        )
        manejar_fallo(notificacion, exc)
        return "fallida"
    return "enviada"


def procesar_lote(tamano: int = TAMANO_LOTE, obtener_canal=None) -> Resultado:
    """Toma un lote de pendientes, las envía y guarda su estado en una sola transacción."""
    obtener_canal = obtener_canal or cargar_resolver()
    resultado = Resultado()
    with transaction.atomic():
        for notificacion in tomar_pendientes(tamano):
            estado = procesar(notificacion, obtener_canal)
            campo = f"{estado}s"  # enviadas, fallidas, pospuestas
            setattr(resultado, campo, getattr(resultado, campo) + 1)
    return resultado
