"""
MIRA Backend - Endpoint URL Validation (SSRF Prevention)
Strictly prevents Server-Side Request Forgery by rejecting private networks, loopbacks, and cloud metadata IPs.
"""
import socket
import ipaddress
from urllib.parse import urlparse
from app.services.ai.base_provider import SSRFValidationError


BLOCKED_HOSTNAMES = {
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
    "metadata.google.internal",
    "instance-data",
}


def validate_custom_endpoint(url: str) -> str:
    """
    Validate that a custom endpoint is a safe, public HTTPS destination.
    Rejects private IP ranges, loopbacks, link-local, and cloud metadata addresses.
    Returns the normalized URL string on success, or raises SSRFValidationError.
    """
    if not url:
        raise SSRFValidationError("Endpoint URL cannot be empty.")

    clean_url = url.strip()

    try:
        parsed = urlparse(clean_url)
    except Exception as e:
        raise SSRFValidationError(f"Invalid URL structure: {e}")

    # Enforce HTTPS for online AI provider endpoints
    if parsed.scheme.lower() != "https":
        raise SSRFValidationError("Custom endpoint must use secure HTTPS protocol.")

    hostname = parsed.hostname
    if not hostname:
        raise SSRFValidationError("Endpoint URL must include a valid hostname.")

    hostname_lower = hostname.lower()

    # Check blocked string hostnames
    if hostname_lower in BLOCKED_HOSTNAMES or hostname_lower.endswith(".local") or hostname_lower.endswith(".internal"):
        raise SSRFValidationError(f"Access to '{hostname}' is forbidden for security.")

    # Check literal IP address
    try:
        ip = ipaddress.ip_address(hostname_lower)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise SSRFValidationError("Endpoints on private or reserved IP ranges are forbidden.")
    except ValueError:
        # It's a domain name, resolve DNS to verify target IP is not internal
        try:
            addr_info = socket.getaddrinfo(hostname, None)
            for res in addr_info:
                ip_str = res[4][0]
                ip = ipaddress.ip_address(ip_str)
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
                    raise SSRFValidationError(f"Resolved IP {ip_str} for '{hostname}' is on a private network.")
        except socket.gaierror:
            # If domain cannot be resolved at validation time
            raise SSRFValidationError(f"Could not resolve domain name '{hostname}'.")

    # Remove trailing slash for consistency
    return clean_url.rstrip("/")
