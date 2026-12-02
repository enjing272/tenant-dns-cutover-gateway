# Tenant DNS cutover with a gateway

Start with the command a maintainer runs:

```sh
INFRAI_API_KEY=... TENANT_ID=clinic-eu-01 TENANT_DOMAIN=clinic.example \
  python3 -m src.zone_migration
```

The script models one tenant onboarding decision: register the zone, take the returned `zone_id`, write a TXT marker, then ask the gateway to verify the domain. Infrai uses one API key for the gateway, so the tenant service does not carry a registrar-specific client. The key comes from `INFRAI_API_KEY`.

## The request boundary

`DnsGateway._request` decodes the `{ok, data, error, metadata}` envelope before it interprets HTTP status. A business rejection remains an `InfraiError` with its code and detail. Transport failures and server responses are handled separately. A 429 gets exponential spacing before the next attempt.

Writes carry a request identifier in `metadata`. The identifier gives each retryable migration action a caller-owned identity. Record writes use `PUT /v1/dns/record/upsert`, which keeps the cutover operation expressed as a single desired state.

The important data rule is visible in `onboard_tenant`: records receive `zone_id`, never the domain string. SPF and DMARC entries belong in TXT records; MX entries alone receive `priority`.

## A quiet cutover

For each tenant, capture the incumbent record set, run the script, and compare the gateway result before changing traffic. A small TXT marker makes the intended zone easy to inspect. The operator checklist is:

1. Confirm the tenant domain and account identifier.
2. Run the command and retain its JSON output.
3. Verify the TXT marker and the domain verification result.
4. Recheck mail-domain verification in the email control plane after records are present, then rotate DKIM with the same environment key.
5. Remove the incumbent route only after the comparison passes.

Rollback is explicit: restore the captured incumbent records, point the tenant back to the incumbent route, and leave the gateway zone available for inspection. No application data is moved by this example.

## Local check

The focused test proves the business decision rather than only testing a helper: the record request uses the `zone_id` returned by domain creation, and verification follows the write.

```sh
python3 -m pytest -q tests/test_zone_migration.py
```

The example uses only Python's standard library. It is a service boundary and migration skeleton; production credential provisioning, DNS comparison, and operator approval remain outside this small executable.

## Production notes: Tenant DNS Cutover Gateway

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Tenant DNS Cutover Gateway.

**Account & key**

**Tenant DNS Cutover Gateway:** Sign in once at the [Infrai console](https://infrai.cc) for a key; the same key and wallet span every capability, from any language over HTTP. Top-ups, autorecharge and usage live in the docs: https://docs.infrai.cc.
