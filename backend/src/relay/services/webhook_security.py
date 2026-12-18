import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

from relay.services.errors import InvalidWebhookDestinationError


def _address_is_blocked(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return any(
        (
            address.is_private,
            address.is_loopback,
            address.is_link_local,
            address.is_multicast,
            address.is_reserved,
            address.is_unspecified,
        )
    )


async def validate_webhook_url(url: str, *, allow_private: bool) -> None:
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise InvalidWebhookDestinationError("The webhook URL is malformed.") from exc
    if parsed.scheme not in {"http", "https"}:
        raise InvalidWebhookDestinationError("Webhook URLs must use http or https.")
    if not parsed.hostname:
        raise InvalidWebhookDestinationError("Webhook URLs must include a hostname.")
    if parsed.username or parsed.password:
        raise InvalidWebhookDestinationError("Webhook URLs cannot contain credentials.")
    if parsed.fragment:
        raise InvalidWebhookDestinationError("Webhook URLs cannot contain fragments.")

    host = parsed.hostname
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, port, 0, socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise InvalidWebhookDestinationError(
            f"Webhook hostname could not be resolved: {host}"
        ) from exc
    if not infos:
        raise InvalidWebhookDestinationError(f"Webhook hostname resolved to no addresses: {host}")

    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not allow_private and _address_is_blocked(address):
            raise InvalidWebhookDestinationError(
                "Webhook destinations cannot resolve to private, loopback, link-local, "
                "reserved, multicast, or unspecified addresses."
            )
