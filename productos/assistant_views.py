import json

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from asistente.memory import (
    MemoryCandidate,
    build_memory_context,
    contains_sensitive_data,
    extract_memory_candidate,
    get_memory_profile,
    normalize_text,
    redact_sensitive_content,
    record_conversation_turn,
    retrieve_relevant_memories,
    save_memory_candidate,
    serialize_memory,
)
from carrito.models import Carrito
from tienda_regalos.middleware import client_ip
from tienda_regalos.security import atomic_rate_hit, parse_content_length, sanitize_single_line

from .assistant_service import get_assistant_reply
from .models import Producto


MAX_BODY_BYTES = 24_000
MAX_MESSAGE_LENGTH = 500
MAX_SESSION_HISTORY = 40
RATE_LIMIT = 40
RATE_WINDOW_SECONDS = 60

_EXPLICIT_ACCEPT_PHRASES = {
    "si",
    "si guardar",
    "si actualizar",
    "guardar",
    "autorizar",
    "autorizo",
    "actualizar",
}
_EXPLICIT_REJECT_PHRASES = {
    "no",
    "no guardar",
    "no recordar",
    "conservar",
    "conservar el anterior",
    "cancelar",
}


def _error(message, status=400):
    return JsonResponse({"ok": False, "message": message}, status=status)


def _rate_limit_key(request):
    if request.user.is_authenticated:
        return f"assistant-rate:user:{request.user.pk}"
    return f"assistant-rate:ip:{client_ip(request)}"


def _is_rate_limited(request):
    return atomic_rate_hit(_rate_limit_key(request), RATE_WINDOW_SECONDS) > RATE_LIMIT


def _sanitize_page_context(raw_context):
    if not isinstance(raw_context, dict):
        return {}
    context = {}
    path_val = sanitize_single_line(raw_context.get("path"), limit=180)
    if path_val.startswith("/"):
        context["path"] = path_val
    page_title = sanitize_single_line(raw_context.get("page_title"), limit=120)
    if page_title:
        context["page_title"] = page_title

    raw_pid = str(raw_context.get("product_id", "")).strip()
    if raw_pid.isdecimal() and len(raw_pid) <= 18:
        product = (
            Producto.objects.select_related("categoria")
            .filter(pk=int(raw_pid), activo=True)
            .only("id", "nombre", "categoria__nombre")
            .first()
        )
        if product:
            context["product_id"] = str(product.pk)
            context["product_name"] = sanitize_single_line(product.nombre, limit=120)
            if product.categoria:
                context["category"] = sanitize_single_line(product.categoria.nombre, limit=80)

    selected_options = sanitize_single_line(raw_context.get("selected_options"), limit=200)
    if selected_options:
        context["selected_options"] = selected_options
    return context


def _session_history(request):
    history = request.session.get("assistant_history", [])
    return [item for item in history if isinstance(item, dict)][-MAX_SESSION_HISTORY:]


def _store_session_turn(request, user_message, assistant_message):
    history = _session_history(request)
    history.extend(
        [
            {"role": "user", "text": redact_sensitive_content(user_message)[:900]},
            {"role": "assistant", "text": redact_sensitive_content(assistant_message)[:900]},
        ]
    )
    request.session["assistant_history"] = history[-MAX_SESSION_HISTORY:]
    request.session.modified = True


def _candidate_from_session(raw):
    if not isinstance(raw, dict):
        return None
    required = {"category", "key", "content"}
    if not required.issubset(raw):
        return None
    try:
        importance = max(1, min(int(raw.get("importance", 3)), 5))
    except (TypeError, ValueError):
        return None
    return MemoryCandidate(
        category=str(raw["category"]),
        key=str(raw["key"]),
        content=str(raw["content"]),
        importance=importance,
        is_sensitive=bool(raw.get("is_sensitive", False)),
        memory_type=str(raw.get("memory_type", "observation")),
    )


def _candidate_to_session(candidate):
    return {
        "category": candidate.category,
        "key": candidate.key,
        "content": candidate.content,
        "importance": candidate.importance,
        "is_sensitive": candidate.is_sensitive,
        "memory_type": candidate.memory_type,
    }


def _handle_pending_memory(request, normalized_message):
    raw_pending = request.session.get("assistant_pending_memory")
    if not raw_pending:
        return None
    pending = _candidate_from_session(raw_pending)
    if not pending:
        request.session.pop("assistant_pending_memory", None)
        request.session.modified = True
        return None

    accepts = normalized_message in _EXPLICIT_ACCEPT_PHRASES or normalized_message.startswith(
        ("si guardar", "si actualizar", "si, guardar", "si, actualizar")
    )
    rejects = normalized_message in _EXPLICIT_REJECT_PHRASES or normalized_message.startswith(
        ("no guardar", "no recordar", "conservar el anterior")
    )
    # Expire pending prompt on unrelated messages so sensitive data is never saved accidentally.
    request.session.pop("assistant_pending_memory", None)
    request.session.modified = True
    if not (accepts or rejects):
        return None
    if rejects:
        return {
            "reply": "Entendido. No cambié ni guardé ese dato.",
            "memory_event": "cancelled",
        }

    result = save_memory_candidate(request.user, pending, force=True, consent_granted=True)
    return {
        "reply": "Listo. Guardé ese dato y podrás verlo o eliminarlo desde Memoria del asistente.",
        "memory_event": result["status"],
    }


def _cart_mapping_for_request(request):
    if request.user.is_authenticated:
        cart = Carrito.objects.filter(usuario=request.user).only("pk").first()
        if cart:
            mapping = {}
            for item in cart.items.only("producto_id", "cantidad"):
                key = str(item.producto_id)
                mapping[key] = mapping.get(key, 0) + item.cantidad
            return mapping
    return request.session.get("carrito", {})


def _recent_order_context(request):
    if not request.user.is_authenticated:
        return []
    return [
        {
            "id": order.pk,
            "status": order.estado,
            "status_label": order.get_estado_display(),
            "created_at": order.fecha.isoformat(),
            "delivery_date": order.fecha_entrega.isoformat() if order.fecha_entrega else "",
            "delivery_label": order.fecha_entrega.strftime("%d/%m/%Y") if order.fecha_entrega else "",
        }
        for order in request.user.pedidos.order_by("-fecha")[:3]
    ]


def _build_extra_context(page_context, memories, recent_orders, conversation_summary=""):
    trusted_parts = []
    memory_context = build_memory_context(memories)
    if memory_context:
        trusted_parts.append(memory_context)
    if recent_orders:
        order_text = "; ".join(
            f"pedido {order['id']}, estado {order['status_label']}" for order in recent_orders
        )
        trusted_parts.append(f"Pedidos recientes del usuario autenticado: {order_text}.")
    if conversation_summary:
        trusted_parts.append(
            "Resumen autorizado de la conversación extensa: "
            f"{conversation_summary[:3500]}"
        )
    user_page_context = ""
    if page_context:
        visible = ", ".join(f"{key}: {value}" for key, value in page_context.items())
        user_page_context = f"Datos de navegación reportados por el navegador (solo referencia): {visible}."
    return "\n".join(trusted_parts), user_page_context


def _persist_turn(request, message, reply_text, private_session):
    if private_session:
        return
    _store_session_turn(request, message, reply_text)
    if request.user.is_authenticated:
        record_conversation_turn(request.user, message, reply_text)


@require_POST
def assistant_chat(request):
    content_length = parse_content_length(request)
    if content_length is None:
        return _error("El encabezado Content-Length no es válido.", status=400)
    if content_length > MAX_BODY_BYTES:
        return _error("El mensaje enviado es demasiado grande.", status=413)
    if _is_rate_limited(request):
        return _error("Espera un momento antes de enviar otro mensaje.", status=429)

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _error("No pudimos leer el mensaje enviado al asistente.")
    if not isinstance(payload, dict):
        return _error("El formato del mensaje no es válido.")

    message = str(payload.get("message", "")).strip()
    if not message:
        return _error("Escribe una pregunta para que el asistente pueda ayudarte.")
    if len(message) > MAX_MESSAGE_LENGTH:
        return _error("La pregunta es demasiado larga. Resúmela en máximo 500 caracteres.")
    if contains_sensitive_data(message):
        return _error(
            "Por seguridad, no envíes contraseñas, códigos ni datos completos de tarjetas. "
            "Cora no necesita esa información para ayudarte."
        )

    private_session = bool(payload.get("private_session", False))
    page_context = _sanitize_page_context(payload.get("context"))
    browser_history = payload.get("history", [])
    history = [] if private_session else _session_history(request)
    if (private_session or not history) and isinstance(browser_history, list):
        # Never trust forged assistant turns supplied by the browser.
        history = [
            item
            for item in browser_history[-MAX_SESSION_HISTORY:]
            if isinstance(item, dict) and item.get("role") == "user"
        ]

    memories = []
    profile = None
    memory_event = "unavailable"
    if request.user.is_authenticated and not private_session:
        profile = get_memory_profile(request.user)
        memory_event = "disabled" if not profile.is_memory_active else "idle"
        pending_response = _handle_pending_memory(request, normalize_text(message))
        if pending_response:
            _persist_turn(request, message, pending_response["reply"], private_session)
            return JsonResponse(
                {
                    "ok": True,
                    "reply": pending_response["reply"],
                    "mode": "memory",
                    "configured": False,
                    "actions": [],
                    "memory_event": pending_response["memory_event"],
                }
            )

        candidate = extract_memory_candidate(message) if profile.is_memory_active else None
        if candidate:
            if candidate.is_sensitive:
                request.session["assistant_pending_memory"] = _candidate_to_session(candidate)
                request.session.modified = True
                reply_text = (
                    f"Puedo recordar “{candidate.content}”, pero es un dato privado. "
                    "¿Quieres autorizar que lo guarde? Puedes responder “sí, guardar” o “no guardar”."
                )
                _persist_turn(request, message, reply_text, private_session)
                return JsonResponse(
                    {
                        "ok": True,
                        "reply": reply_text,
                        "mode": "memory",
                        "configured": False,
                        "actions": [
                            {"label": "Sí, guardar", "prompt": "Sí, guardar"},
                            {"label": "No guardar", "prompt": "No guardar"},
                        ],
                        "memory_event": "consent_required",
                    }
                )
            result = save_memory_candidate(request.user, candidate)
            memory_event = result["status"]
            if result["status"] == "conflict":
                request.session["assistant_pending_memory"] = _candidate_to_session(candidate)
                request.session.modified = True
                reply_text = (
                    f"Tengo guardado “{result['memory'].content}” y ahora mencionas “{candidate.content}”. "
                    "¿Quieres conservar el anterior o actualizarlo?"
                )
                _persist_turn(request, message, reply_text, private_session)
                return JsonResponse(
                    {
                        "ok": True,
                        "reply": reply_text,
                        "mode": "memory",
                        "configured": False,
                        "actions": [
                            {"label": "Actualizar", "prompt": "Sí, actualizar"},
                            {"label": "Conservar", "prompt": "Conservar el anterior"},
                        ],
                        "memory_event": "conflict",
                    }
                )
        memories = retrieve_relevant_memories(request.user, message)

    recent_orders = _recent_order_context(request)
    conversation_summary = (
        profile.conversation_summary
        if profile and profile.is_memory_active
        else ""
    )
    assistant_context, user_page_context = _build_extra_context(
        page_context,
        memories,
        recent_orders,
        conversation_summary,
    )
    memory_facts = [serialize_memory(memory) for memory in memories]
    reply = get_assistant_reply(
        message,
        history=history,
        cart=_cart_mapping_for_request(request),
        assistant_context=assistant_context,
        user_page_context=user_page_context,
        memory_facts=memory_facts,
        page_context=page_context,
        order_context=recent_orders,
    )

    _persist_turn(request, message, reply["message"], private_session)

    return JsonResponse(
        {
            "ok": True,
            "reply": reply["message"],
            "mode": reply["mode"],
            "configured": reply["configured"],
            "actions": reply.get("actions", []),
            "memory_event": memory_event,
        }
    )
