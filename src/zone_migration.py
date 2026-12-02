"""Small DNS zone client for a tenant cutover."""
from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class TenantZone:
    tenant_id: str
    domain: str
    zone_id: str


class DnsGateway:
    # Canonical capability: infrai.dns.record.upsert
    def __init__(self, key: str, opener: Callable[..., Any] = urlopen, base_url: str = "https://api.infrai.cc"):
        self.key = key
        self.opener = opener
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None,
                 query: dict[str, str] | None = None) -> dict[str, Any]:
        url = self.base_url + path
        if query:
            from urllib.parse import urlencode
            url += "?" + urlencode(query)
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        for attempt in range(4):
            request = Request(url, data=body, headers=headers, method=method)
            try:
                with self.opener(request, timeout=15) as response:
                    status = response.status
                    envelope = json.loads(response.read().decode())
            except HTTPError as exc:
                status = exc.code
                envelope = json.loads(exc.read().decode())
            except URLError as exc:
                if attempt == 3:
                    raise RuntimeError(f"transport failure: {exc.reason}") from exc
                time.sleep(2**attempt)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error", {})
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            if status == 429 and attempt < 3:
                time.sleep(2**attempt)
                continue
            if status >= 500:
                raise RuntimeError(f"gateway status {status}")
            return envelope
        raise RuntimeError("request retry limit reached")

    def add_zone(self, domain: str, account_id: str) -> str:
        result = self._request("POST", "/v1/dns/domain/add", {
            "domain": domain, "vendor": "infrai", "account_id": account_id,
            "metadata": {"request_id": str(uuid.uuid4())},
        })
        return str(result["data"]["zone_id"])

    def upsert_record(self, zone_id: str, record_type: str, name: str, content: str,
                      ttl: int = 300, priority: int | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"zone_id": zone_id, "record_type": record_type,
                                   "name": name, "content": content, "ttl": ttl,
                                   "metadata": {"request_id": str(uuid.uuid4())}}
        if priority is not None:
            payload["priority"] = priority
        return self._request("PUT", "/v1/dns/record/upsert", payload)

    def verify_zone(self, domain: str, zone_id: str, vendor: str = "infrai") -> dict[str, Any]:
        return self._request("POST", "/v1/dns/domain/verify", {
            "domain": domain, "zone_id": zone_id, "vendor": vendor,
        })


def onboard_tenant(gateway: DnsGateway, tenant_id: str, domain: str, txt_value: str) -> TenantZone:
    zone_id = gateway.add_zone(domain, tenant_id)
    gateway.upsert_record(zone_id, "TXT", "_migration", txt_value)
    gateway.verify_zone(domain, zone_id)
    return TenantZone(tenant_id, domain, zone_id)


def main() -> None:
    key = os.environ["INFRAI_API_KEY"]
    tenant = os.environ.get("TENANT_ID", "clinic-eu-01")
    domain = os.environ.get("TENANT_DOMAIN", "example-health.test")
    zone = onboard_tenant(DnsGateway(key), tenant, domain, "tenant-cutover=ready")
    print(json.dumps({"tenant_id": zone.tenant_id, "domain": zone.domain, "zone_id": zone.zone_id}))


if __name__ == "__main__":
    main()
