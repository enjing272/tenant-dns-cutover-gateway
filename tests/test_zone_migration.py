import io
import json

from src.zone_migration import DnsGateway, onboard_tenant


class Reply:
    status = 200

    def __init__(self, data):
        self.data = json.dumps({"ok": True, "data": data}).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.data


def test_onboarding_uses_returned_zone_id_for_record_and_verifies():
    calls = []

    def opener(request, timeout):
        calls.append((request.method, request.full_url, json.loads(request.data) if request.data else None))
        if request.full_url.endswith("/domain/add"):
            return Reply({"zone_id": "zone-42"})
        return Reply({"zone_id": "zone-42"})

    zone = onboard_tenant(DnsGateway("test-key", opener, "https://gateway.test"),
                          "tenant-7", "clinic.example", "tenant-cutover=ready")
    assert zone.zone_id == "zone-42"
    assert calls[1][0] == "PUT"
    assert calls[1][2]["zone_id"] == "zone-42"
    assert calls[1][2]["record_type"] == "TXT"
    assert calls[2][0] == "POST"
    assert calls[2][2] == {"domain": "clinic.example", "zone_id": "zone-42", "vendor": "infrai"}
