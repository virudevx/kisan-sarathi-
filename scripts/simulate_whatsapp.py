"""Simulate realistic Meta WhatsApp Cloud API webhooks against localhost."""

import argparse
import hashlib
import hmac
import json
import os
import time
import uuid

import httpx


def _build_meta_payload(phone: str, msg_type: str, content: str) -> dict:
    msg_id = f"wamid.{uuid.uuid4().hex[:16]}"
    message: dict = {
        "from": phone.lstrip("+"),
        "id": msg_id,
        "timestamp": str(int(time.time())),
        "type": msg_type,
    }
    if msg_type == "text":
        message["text"] = {"body": content}
    elif msg_type == "audio":
        message["audio"] = {"id": content or f"media-audio-{uuid.uuid4().hex[:8]}", "mime_type": "audio/ogg; codecs=opus"}
    elif msg_type == "image":
        message["image"] = {
            "id": f"media-img-{uuid.uuid4().hex[:8]}",
            "mime_type": "image/jpeg",
            "caption": content,
        }
    elif msg_type == "document":
        message["document"] = {
            "id": f"media-pdf-{uuid.uuid4().hex[:8]}",
            "mime_type": "application/pdf",
            "filename": "receipt.pdf",
            "caption": content,
        }

    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "mock-waba-id",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"display_phone_number": "15550000000", "phone_number_id": "mock-pnid"},
                            "messages": [message],
                        },
                    }
                ],
            }
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Send realistic WhatsApp webhook payloads to localhost")
    parser.add_argument("--url", default="http://localhost:8000/webhooks/whatsapp", help="Webhook URL")
    parser.add_argument("--phone", default="919876543210", help="Farmer phone number")
    parser.add_argument("--type", choices=["text", "audio", "image", "document"], default="text")
    parser.add_argument("--content", default="माझ्या सोयाबीन बियाण्याची उगवण झाली नाही", help="Text body, media id, or caption")
    parser.add_argument("--secret", default=os.getenv("WHATSAPP_APP_SECRET", ""), help="Optional Meta app secret for HMAC")
    args = parser.parse_args()

    payload = _build_meta_payload(args.phone, args.type, args.content)
    raw = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if args.secret:
        sig = "sha256=" + hmac.new(args.secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
        headers["X-Hub-Signature-256"] = sig

    resp = httpx.post(args.url, content=raw, headers=headers, timeout=10.0)
    print(f"POST {args.url} -> {resp.status_code} {resp.text}")


if __name__ == "__main__":
    main()
