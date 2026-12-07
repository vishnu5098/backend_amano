import hashlib
import hmac
import json
import logging
import os
import re
from http.server import BaseHTTPRequestHandler
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

MAX_WEBHOOK_BYTES = 1_000_000
META_REQUEST_TIMEOUT_SECONDS = 5

WELCOME_TEXT = (
    "Welcome to Amano Assurance! Please select your insurance requirement."
)

CATEGORIES = {
    "health_insurance": "Health Insurance",
    "life_insurance": "Life Insurance",
    "motor_insurance": "Motor Insurance",
}


class MetaApiError(Exception):
    pass


def _welcome_payload():
    return {
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": WELCOME_TEXT},
            "action": {
                "buttons": [
                    {
                        "type": "reply",
                        "reply": {"id": button_id, "title": title},
                    }
                    for button_id, title in CATEGORIES.items()
                ]
            },
        },
    }


def _confirmation_payload(category):
    return {
        "type": "text",
        "text": {
            "body": (
                f"Thank you for your interest in {category}. "
                "Our customer care team will contact you shortly."
            )
        },
    }


def _reply_for_message(message):
    if not isinstance(message, dict):
        return None

    recipient = message.get("from")
    if not isinstance(recipient, str) or not recipient:
        logger.warning("Ignoring incoming message without a sender.")
        return None

    if message.get("type") == "interactive":
        interactive = message.get("interactive")
        if not isinstance(interactive, dict):
            return None
        if interactive.get("type") != "button_reply":
            return None

        button_reply = interactive.get("button_reply")
        if not isinstance(button_reply, dict):
            return None
        button_id = button_reply.get("id")
        if not isinstance(button_id, str):
            return None
        category = CATEGORIES.get(button_id)
        if category is None:
            return None
        return recipient, _confirmation_payload(category)

    return recipient, _welcome_payload()


def _send_cloud_message(recipient, message):
    access_token = os.environ.get("WHATSAPP_TOKEN", "").strip()
    phone_number_id = (
        os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
        or os.environ.get("PHONE_NUMBER_ID", "")
    ).strip()
    api_version = os.environ.get("GRAPH_API_VERSION", "").strip()

    if (
        not access_token
        or not re.fullmatch(r"\d+", phone_number_id)
        or not re.fullmatch(r"v\d+\.\d+", api_version)
    ):
        logger.error("WhatsApp Cloud API configuration is incomplete or invalid.")
        raise MetaApiError("WhatsApp Cloud API is not configured.")

    url = (
        f"https://graph.facebook.com/{api_version}/"
        f"{phone_number_id}/messages"
    )
    body = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        **message,
    }
    request = Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=META_REQUEST_TIMEOUT_SECONDS) as response:
            if not 200 <= response.status < 300:
                raise MetaApiError("Meta Cloud API returned an unsuccessful status.")
            response.read()
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        logger.error("WhatsApp Cloud API request failed.")
        raise MetaApiError("WhatsApp Cloud API request failed.") from exc


def _is_valid_signature(body, signature, app_secret):
    if not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        app_secret.encode("utf-8"),
        body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(signature, expected)


def _incoming_messages(payload):
    entries = payload.get("entry")
    if not isinstance(entries, list):
        raise ValueError("Invalid webhook entries.")

    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Invalid webhook entry.")
        changes = entry.get("changes")
        if not isinstance(changes, list):
            raise ValueError("Invalid webhook changes.")
        for change in changes:
            if not isinstance(change, dict):
                raise ValueError("Invalid webhook change.")
            if change.get("field") != "messages":
                continue
            value = change.get("value")
            if not isinstance(value, dict):
                raise ValueError("Invalid webhook value.")
            messages = value.get("messages", [])
            if not isinstance(messages, list):
                raise ValueError("Invalid messages list.")
            if not all(isinstance(message, dict) for message in messages):
                raise ValueError("Invalid message.")
            yield from messages


class handler(BaseHTTPRequestHandler):
    def _respond(self, status, body, content_type="application/json"):
        encoded = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def _respond_json(self, status, data):
        self._respond(
            status,
            json.dumps(data, separators=(",", ":")),
        )

    def do_GET(self):
        verify_token = (
            os.environ.get("WHATSAPP_VERIFY_TOKEN")
            or os.environ.get("VERIFY_TOKEN", "")
        ).strip()
        query = parse_qs(urlparse(self.path).query)
        mode = query.get("hub.mode", [""])[0]
        supplied_token = query.get("hub.verify_token", [""])[0]
        challenge = query.get("hub.challenge", [""])[0]

        if not verify_token:
            logger.error("WhatsApp webhook verification token is not configured.")
            self._respond_json(500, {"error": "Server configuration error."})
            return

        if mode != "subscribe" or not hmac.compare_digest(
            supplied_token,
            verify_token,
        ):
            self._respond_json(403, {"error": "Webhook verification failed."})
            return

        self._respond(200, challenge, content_type="text/plain; charset=utf-8")

    def do_POST(self):
        app_secret = (
            os.environ.get("WHATSAPP_APP_SECRET")
            or os.environ.get("META_APP_SECRET", "")
        ).strip()
        if not app_secret:
            logger.error("Meta webhook app secret is not configured.")
            self._respond_json(500, {"error": "Server configuration error."})
            return

        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._respond_json(400, {"error": "Invalid request."})
            return

        if content_length < 0 or content_length > MAX_WEBHOOK_BYTES:
            self._respond_json(413, {"error": "Request too large."})
            return

        body = self.rfile.read(content_length)
        if len(body) != content_length:
            self._respond_json(400, {"error": "Incomplete request."})
            return

        signature = self.headers.get("X-Hub-Signature-256", "")
        if not _is_valid_signature(body, signature, app_secret):
            self._respond_json(403, {"error": "Invalid webhook signature."})
            return

        try:
            payload = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._respond_json(400, {"error": "Invalid JSON payload."})
            return

        if not isinstance(payload, dict):
            self._respond_json(400, {"error": "Invalid webhook payload."})
            return

        webhook_object = payload.get("object")
        if not isinstance(webhook_object, str):
            self._respond_json(400, {"error": "Invalid webhook payload."})
            return
        if webhook_object != "whatsapp_business_account":
            self._respond_json(200, {"status": "ignored"})
            return

        try:
            messages = list(_incoming_messages(payload))
        except ValueError:
            self._respond_json(400, {"error": "Invalid webhook payload."})
            return

        for message in messages:
            reply = _reply_for_message(message)
            if reply is None:
                continue
            recipient, outgoing_message = reply
            try:
                _send_cloud_message(recipient, outgoing_message)
            except MetaApiError:
                self._respond_json(
                    502,
                    {"error": "Temporary message delivery failure."},
                )
                return

        self._respond_json(200, {"status": "received"})

    def log_message(self, format_string, *args):
        # Verification GET URLs contain the verify token as a query parameter.
        return
