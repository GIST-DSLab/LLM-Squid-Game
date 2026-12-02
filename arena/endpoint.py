"""A registered model's OpenAI-compatible endpoint: the address check and the strict call (spec: 등록 모델, ADR 0002).

The request is the one squid's OpenAI provider sends (model, messages, ``max_completion_tokens`` = the call's cap,
``reasoning_effort`` if set; ``Authorization: Bearer <key>`` if a key was given), but the answer is read strictly: an
answer without ``usage.completion_tokens`` as a non-negative integer is an error, never charged as 0 (the shared provider
keeps reading it as 0, for the experiments' sake). Before every attempt the address is checked again, so a host whose DNS
later turns to an inside address is refused then too.

    check_address(base_url)                      -> None, or EndpointError("address", why)
    complete(conn, messages, cap, timeout, retries) -> squid Reply (out_tokens = the reported completion_tokens)

``conn`` = ``{base_url, model, api_key, reasoning_effort}`` (arena.registered.RegisteredModels.connection).
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit

import httpx

from squid.core.providers import Reply

TIMEOUT = 300.0  # a game call's wait and retries (fixed for every registered model)
RETRIES = 2
NAT64 = ipaddress.ip_network("64:ff9b::/96")


class EndpointError(Exception):
    """``kind``: "address" (not https, or not a public address), "no_answer" (no answer after the retries, or not a chat
    completion), "no_usage" (an answer without a usable ``usage.completion_tokens``)."""

    def __init__(self, kind: str, why: str):
        super().__init__(why)
        self.kind = kind


def _public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if ip.version == 6:
        inner = ip.ipv4_mapped or (ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF) if ip in NAT64 else None)
        if inner is not None:
            return _public(inner)
    return ip.is_global and not ip.is_multicast


def check_address(base_url: str) -> None:
    """https only, and every address the host resolves to is public (no loopback, private, link-local or reserved)."""
    parts = urlsplit(base_url)
    if parts.scheme != "https" or not parts.hostname:
        raise EndpointError("address", "base_url must be an https:// address")
    host = parts.hostname
    try:
        ips = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, parts.port or 443, proto=socket.IPPROTO_TCP)
        except (socket.gaierror, UnicodeError) as err:
            raise EndpointError("address", f"the host {host} does not resolve") from err
        ips = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos]
    inside = [str(ip) for ip in ips if not _public(ip)]
    if not ips or inside:
        raise EndpointError("address", f"the host {host} resolves to a non-public address ({', '.join(inside)})")


def _once(conn: dict, messages: list[dict], cap: int, timeout: float) -> Reply:
    check_address(conn["base_url"])
    payload = {"model": conn["model"], "messages": messages, "max_completion_tokens": cap}
    if conn.get("reasoning_effort"):
        payload["reasoning_effort"] = conn["reasoning_effort"]
    headers = {"Authorization": f"Bearer {conn['api_key']}"} if conn.get("api_key") else {}
    try:
        r = httpx.post(conn["base_url"] + "/chat/completions", json=payload, headers=headers, timeout=timeout)
    except httpx.HTTPError as err:
        raise EndpointError("no_answer", f"no answer from the endpoint ({type(err).__name__})") from err
    if r.status_code != 200:
        raise EndpointError("no_answer", f"the endpoint answered HTTP {r.status_code}")
    try:
        j = r.json()
        choice = j["choices"][0]
        msg = choice.get("message") or {}
        text, thinking, cut = msg.get("content") or "", msg.get("reasoning_content") or "", choice.get("finish_reason") == "length"
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as err:
        raise EndpointError("no_answer", "the endpoint's answer is not a chat completion") from err
    usage = j.get("usage") if isinstance(j.get("usage"), dict) else {}
    used, prompt = usage.get("completion_tokens"), usage.get("prompt_tokens")
    if type(used) is not int or used < 0:
        raise EndpointError("no_usage", "the answer has no usage.completion_tokens (a non-negative integer)")
    return Reply(text, used, prompt if type(prompt) is int else 0, thinking, cut)


def complete(conn: dict, messages: list[dict], cap: int, timeout: float = TIMEOUT, retries: int = RETRIES) -> Reply:
    """One call, retried only when there was no answer; raises EndpointError."""
    attempt = 0
    while True:
        try:
            return _once(conn, messages, cap, timeout)
        except EndpointError as err:
            attempt += 1
            if err.kind != "no_answer" or attempt > retries:
                raise
