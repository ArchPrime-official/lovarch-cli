"""Client for the ``cli-ai-generate`` Edge Function.

This is the ONLY path the premium CLI (and the future MCP server) should use to
run paid image generation. It forces the call through the Lovarch platform,
which debits the authenticated user's credits by the 1000cr=$1 rule and refunds
on failure. The CLI must never call OpenAI/Mapbox/etc. directly in premium mode
— doing so bypasses the credit system.

Returns the generated image as raw bytes for the caller to persist (Fase 2 adds
server-side Storage persistence tied to the user's Lovarch account).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Literal

import httpx

from lovarch_cli.auth.session import LovarchSession

def _timeout_message(op: str) -> str:
    """Il caso peggiore di un timeout è il silenzio: l'utente non sa se ha
    pagato né dove guardare. La generazione spesso CONTINUA sul server e
    l'asset finisce in galleria; se fallisce davvero, i crediti tornano.
    Nessun retry automatico qui: ripetere una chiamata che addebita crediti
    rischierebbe un doppio addebito."""
    return (
        f"{op}: il server non ha risposto in tempo. L'operazione potrebbe essere "
        "ancora in corso — controlla `lovarch media list` (immagini/render) o "
        "`lovarch jobs list` (video). Eventuali crediti addebitati senza "
        "risultato vengono rimborsati automaticamente."
    )


CLI_AI_GENERATE_PATH = "/functions/v1/cli-ai-generate"
CLI_AI_TEXT_PATH = "/functions/v1/cli-ai-text"
CLI_DATA_PATH = "/functions/v1/cli-data"
CLI_WRITE_PATH = "/functions/v1/cli-write"
API_V1_PATH = "/functions/v1/api-v1"
# Image generation with gpt-image-2 can take 10-60s; give it generous headroom.
_IMAGE_TIMEOUT = 200.0
_TEXT_TIMEOUT = 300.0

Quality = Literal["low", "medium", "high"]
Mode = Literal["generate", "edit"]
Role = Literal["executor", "verifier", "chief"]


class AiGatewayError(Exception):
    """Generic failure calling cli-ai-generate."""


class ApiCallError(AiGatewayError):
    """Errore restituito da un'operazione della api-v1 (con lo status e il payload)."""

    def __init__(self, message: str, status_code: int = 0, payload: dict | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload or {}


class InsufficientCreditsError(AiGatewayError):
    """The user does not have enough credits for the requested operation."""

    def __init__(self, available: int, needed: int) -> None:
        self.available = available
        self.needed = needed
        super().__init__(
            f"Crediti insufficienti: disponibili {available}, richiesti {needed}."
        )


@dataclass
class AiImageResult:
    """Result of a successful image generation via the platform gateway.

    Cost is expressed ONLY in the user's credits — provider amounts never
    reach the client.
    """

    image_bytes: bytes
    content_type: str
    revised_prompt: str | None
    credits_charged: int
    balance: int | None
    is_admin: bool


@dataclass
class AiTextResult:
    """Result of a successful text generation via cli-ai-text."""

    text: str
    model: str
    input_tokens: int
    output_tokens: int
    credits_charged: int
    balance: int | None
    is_admin: bool


def _decode_data_url(data_url: str) -> tuple[bytes, str]:
    """Split a ``data:<mime>;base64,<payload>`` URL into (bytes, content_type)."""
    if not data_url.startswith("data:"):
        raise AiGatewayError("Risposta immagine non è un data URL.")
    header, _, payload = data_url.partition(",")
    if not payload:
        raise AiGatewayError("Risposta immagine senza payload base64.")
    content_type = header[len("data:") :].split(";")[0] or "image/png"
    try:
        return base64.b64decode(payload), content_type
    except (ValueError, TypeError) as exc:  # pragma: no cover - defensive
        raise AiGatewayError(f"Base64 immagine non valido: {exc}") from exc


class LovarchAiGateway:
    """Thin client over ``cli-ai-generate`` bound to a premium session."""

    def __init__(self, session: LovarchSession) -> None:
        self._session = session

    async def generate_image(
        self,
        prompt: str,
        *,
        quality: Quality = "medium",
        aspect: str = "1:1",
        mode: Mode = "generate",
        image_urls: list[str] | None = None,
        operation_type: str | None = None,
    ) -> AiImageResult:
        """Generate (or edit) an image via the platform, debiting credits.

        Raises ``InsufficientCreditsError`` on HTTP 402 and ``AiGatewayError``
        on any other non-success response.
        """
        body: dict[str, object] = {
            "mode": mode,
            "prompt": prompt,
            "quality": quality,
            "aspect": aspect,
        }
        if image_urls:
            body["image_urls"] = image_urls
        if operation_type:
            body["operation_type"] = operation_type

        try:
            response = await self._session.request(
                "POST", CLI_AI_GENERATE_PATH, json=body, timeout=_IMAGE_TIMEOUT
            )
        except httpx.TimeoutException as exc:
            raise AiGatewayError(_timeout_message('Generazione immagine')) from exc

        try:
            data = response.json()
        except ValueError:
            data = {}

        if response.status_code == 402:
            raise InsufficientCreditsError(
                available=int(data.get("credits_available", 0) or 0),
                needed=int(data.get("credits_needed", 0) or 0),
            )

        if response.status_code != 200 or not data.get("ok"):
            detail = data.get("error") if isinstance(data, dict) else None
            raise AiGatewayError(
                f"cli-ai-generate ha risposto {response.status_code}: {detail or 'errore sconosciuto'}"
            )

        image_bytes, content_type = _decode_data_url(str(data.get("image_base64", "")))
        return AiImageResult(
            image_bytes=image_bytes,
            content_type=content_type,
            revised_prompt=data.get("revised_prompt"),
            credits_charged=int(data.get("credits_charged", 0) or 0),
            balance=data.get("balance"),
            is_admin=bool(data.get("is_admin", False)),
        )

    async def generate_text(
        self,
        prompt: str | None = None,
        *,
        messages: list[dict] | None = None,
        role: Role = "executor",
        model: str | None = None,
        system: str | None = None,
        max_tokens: int | None = None,
        language: str | None = None,
        operation_type: str | None = None,
    ) -> AiTextResult:
        """Generate text via cli-ai-text, debiting the user's credits.

        Model selection is server-side: pass a ``role`` (executor|verifier|
        chief) for the platform default, or an explicit ``model`` from the
        platform catalog. ``language`` enforces strict output language.
        """
        body: dict[str, object] = {}
        if model:
            body["model"] = model
        else:
            body["role"] = role
        if prompt:
            body["prompt"] = prompt
        if messages:
            body["messages"] = messages
        if system:
            body["system"] = system
        if max_tokens:
            body["max_tokens"] = max_tokens
        if language:
            body["language"] = language
        if operation_type:
            body["operation_type"] = operation_type

        try:
            response = await self._session.request(
                "POST", CLI_AI_TEXT_PATH, json=body, timeout=_TEXT_TIMEOUT
            )
        except httpx.TimeoutException as exc:
            raise AiGatewayError(_timeout_message('Generazione testo')) from exc
        try:
            data = response.json()
        except ValueError:
            data = {}

        if response.status_code == 402:
            raise InsufficientCreditsError(
                available=int(data.get("credits_available", 0) or 0),
                needed=int(data.get("credits_needed", 0) or 0),
            )
        if response.status_code != 200 or not data.get("ok"):
            detail = data.get("error") if isinstance(data, dict) else None
            raise AiGatewayError(
                f"cli-ai-text ha risposto {response.status_code}: {detail or 'errore sconosciuto'}"
            )

        usage = data.get("usage") or {}
        return AiTextResult(
            text=str(data.get("text", "")),
            model=str(data.get("model", "")),
            input_tokens=int(usage.get("input_tokens", 0) or 0),
            output_tokens=int(usage.get("output_tokens", 0) or 0),
            credits_charged=int(data.get("credits_charged", 0) or 0),
            balance=data.get("balance"),
            is_admin=bool(data.get("is_admin", False)),
        )

    async def get_user_context(
        self, lead_id: str | None = None, *, timeout: float = 60.0
    ) -> dict:
        """Fetch the personalization bundle (cli-user-context).

        Returns the raw bundle dict — brand, style, fiscal, signature_line,
        preferences (incl. mandatory output language and ``measurement_unit``)
        and ``prompt_block`` ready to prepend to any agent prompt.
        """
        body: dict[str, object] = {}
        if lead_id:
            body["lead_id"] = lead_id
        try:
            response = await self._session.request(
                "POST", "/functions/v1/cli-user-context", json=body, timeout=timeout
            )
        except httpx.TimeoutException as exc:
            raise AiGatewayError(_timeout_message('Operazione')) from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code != 200 or not data.get("ok"):
            detail = data.get("error") if isinstance(data, dict) else None
            raise AiGatewayError(
                f"cli-user-context ha risposto {response.status_code}: {detail or 'errore sconosciuto'}"
            )
        return data

    async def data(self, resource: str, **params: object) -> dict:
        """Read the user's own Lovarch data / save deliverables (cli-data).

        Resources: media_list, media_get, worlds_list, cad_list, projects_list,
        project_get, financial_summary, contracts_list, leads_list, prezzario,
        deliverable_save, deliverable_download. All owner-scoped server-side.
        """
        body: dict[str, object] = {"resource": resource, **params}
        try:
            response = await self._session.request(
                "POST", CLI_DATA_PATH, json=body, timeout=120.0
            )
        except httpx.TimeoutException as exc:
            raise AiGatewayError(_timeout_message('Lettura dati')) from exc
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        if response.status_code != 200 or not payload.get("ok"):
            detail = payload.get("error") if isinstance(payload, dict) else None
            raise AiGatewayError(
                f"cli-data/{resource} ha risposto {response.status_code}: {detail or 'errore sconosciuto'}"
            )
        return payload

    async def write(self, action: str, **params: object) -> dict:
        """Write management data to the user's own Lovarch account (cli-write).

        Actions: create_lead, update_lead_status, create_project, create_proposal,
        create_contract, create_task, create_supplier, create_audience,
        create_campaign, create_financial_transaction, create_financial_category.

        Owner-scoped server-side (a team member writes into the owner's account).
        No credits are debited — it is the user's own data.
        """
        body: dict[str, object] = {"action": action, **params}
        try:
            response = await self._session.request(
                "POST", CLI_WRITE_PATH, json=body, timeout=60.0
            )
        except httpx.TimeoutException as exc:
            raise AiGatewayError(_timeout_message("Scrittura dati")) from exc
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        if response.status_code != 200 or not payload.get("ok"):
            detail = payload.get("error") if isinstance(payload, dict) else None
            # missing_field devolve QUAL campo falta: dá para dizer ao utente.
            field = payload.get("field") if isinstance(payload, dict) else None
            hint = payload.get("hint") if isinstance(payload, dict) else None
            msg = hint or detail or "errore sconosciuto"
            if field and not hint:
                msg = f"{msg} (campo: {field})"
            raise AiGatewayError(f"cli-write/{action}: {msg}")
        return payload

    async def api(self, action: str, params: dict | None = None, timeout: float = 180.0) -> dict:
        """Chiama QUALSIASI operazione della api-v1 (`modulo.azione`) — la stessa superficie
        del connettore MCP (Claude, ChatGPT). Restituisce il payload; errore leggibile se
        `ok` è falso o lo status è >= 400 (con hint/campo quando il server li manda)."""
        body: dict[str, object] = {**(params or {}), "action": action}
        try:
            response = await self._session.request("POST", API_V1_PATH, json=body, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise AiGatewayError(_timeout_message(action)) from exc
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {"result": payload}
        if response.status_code >= 400 or payload.get("ok") is False:
            detail = payload.get("hint") or payload.get("detail") or payload.get("error") or "errore sconosciuto"
            field = payload.get("field")
            raise ApiCallError(
                f"{action}: {detail}" + (f" (campo: {field})" if field and not payload.get("hint") else ""),
                status_code=response.status_code,
                payload=payload,
            )
        return payload

    async def api_actions(self) -> list[str]:
        """Elenco delle operazioni della api-v1 (il server le restituisce su GET)."""
        response = await self._session.request("GET", API_V1_PATH, timeout=30.0)
        try:
            payload = response.json()
        except ValueError:
            return []
        actions = payload.get("actions") if isinstance(payload, dict) else None
        return [a for a in actions if isinstance(a, str)] if isinstance(actions, list) else []

    async def upload_file(self, path: str, purpose: str, project_id: str | None = None) -> dict:
        """Carica un file locale nel workspace e restituisce il riferimento da passare alle
        operazioni che accettano file (`storage_path`).

        Piante del Progetta → `progetta.upload_url` (bucket del progetto); presentazioni →
        `files.upload` purpose=proposal; tutto il resto (immagini/video di riferimento) →
        `files.upload` purpose=media. Poi PUT dei byte sull'URL firmato (2 ore).

        Progetta: il file deve stare nella cartella del progetto — con `project_id` va lì; senza,
        il server crea l'id della bozza (restituito in `project_id`) da passare a create. Il
        Content-Type del PUT è quello scelto dal server (il bucket accetta solo la sua lista)."""
        import mimetypes
        from pathlib import Path

        file = Path(path).expanduser()
        if not file.is_file():
            raise AiGatewayError(f"File non trovato: {file}")
        data = file.read_bytes()
        content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        meta = {"file_name": file.name, "content_type": content_type, "size": len(data)}
        module = purpose.split(".", 1)[0].lower()
        if module == "progetta":
            ticket = await self.api("progetta.upload_url", {**meta, **({"project_id": project_id} if project_id else {})})
        else:
            kind = "proposal" if module in ("proposals", "proposal", "proposte") else "media"
            ticket = await self.api("files.upload", {"purpose": kind, **meta})
        url = ticket.get("upload_url")
        if not isinstance(url, str) or not url:
            raise AiGatewayError("upload: risposta senza upload_url")
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=30.0)) as client:
            put_type = ticket.get("content_type") if isinstance(ticket.get("content_type"), str) else content_type
            put = await client.put(url, content=data, headers={"Content-Type": put_type, "x-upsert": "false"})
        if put.status_code >= 300:
            raise AiGatewayError(f"Caricamento non riuscito ({put.status_code}): {put.text[:200]}")
        drop = {"upload_url", "upload_page_url", "headers", "method", "ok", "accepted", "content_type",
                "max_bytes", "expires_in", "hint"}
        return {k: v for k, v in ticket.items() if k not in drop}

    async def workspace(self, action: str, **params: object) -> dict:
        """Elenca e cambia il workspace attivo (api-v1 `workspace.*`).

        Chi collabora con più studi ha più workspace: il proprio e quelli di chi
        lo ha invitato. Il workspace attivo decide di chi sono i dati e da chi
        escono i crediti — per questo ogni comando che scrive lo mostra prima.

        Con la sessione premium del CLI il cambio vale per l'account (come il
        selettore dell'app). Una chiave `lvk_` invece resta fissata sul suo
        workspace: è il modello "una chiave per cliente".
        """
        body: dict[str, object] = {"action": f"workspace.{action}", **params}
        try:
            response = await self._session.request(
                "POST", API_V1_PATH, json=body, timeout=30.0
            )
        except httpx.TimeoutException as exc:
            raise AiGatewayError(_timeout_message("Workspace")) from exc
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        if response.status_code != 200 or not payload.get("ok"):
            detail = payload.get("error") if isinstance(payload, dict) else None
            hint = payload.get("hint") or payload.get("detail") if isinstance(payload, dict) else None
            raise AiGatewayError(f"workspace/{action}: {hint or detail or 'errore sconosciuto'}")
        return payload

    async def platform(
        self, function: str, body: dict, *, timeout: float = 180.0
    ) -> dict:
        """Call a platform EF (aps-cad, worldlabs-world) with the session token.

        Raises ``InsufficientCreditsError`` on 402; ``AiGatewayError`` otherwise.
        """
        try:
            response = await self._session.request(
                "POST", f"/functions/v1/{function}", json=body, timeout=timeout
            )
        except httpx.TimeoutException as exc:
            raise AiGatewayError(_timeout_message('Operazione')) from exc
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        if response.status_code == 402:
            raise InsufficientCreditsError(
                available=int(payload.get("credits_available", 0) or 0),
                needed=int(payload.get("credits_needed", 0) or 0),
            )
        if response.status_code != 200 or not payload.get("ok"):
            detail = payload.get("error") if isinstance(payload, dict) else None
            raise AiGatewayError(
                f"{function} ha risposto {response.status_code}: {detail or 'errore sconosciuto'}"
            )
        return payload
