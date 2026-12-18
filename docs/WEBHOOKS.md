# Webhooks

## Events

`job.created`, `job.started`, `job.completed`, `job.failed`, `job.cancelled`, `job.retry_scheduled`, `job.dead_lettered`, `worker.online`, `worker.offline`, `schedule.executed`, `workflow.started`, `workflow.completed`, `workflow.failed`, `workflow.cancelled`.

Webhook delivery itself never emits webhook events.

## Register

```sh
curl -X POST http://localhost:8000/api/v1/webhooks \
  -H "Content-Type: application/json" \
  -d '{"name":"billing","url":"https://example.com/hooks/relay","events":["job.completed","workflow.failed"]}'
```

The response contains a `secret` exactly once. Relay stores the secret to sign deliveries; it is never returned by list or get endpoints.

## Delivery

Relay creates a persistent delivery row in the same transaction as the event (an outbox), then the maintenance dispatcher claims it and performs the HTTP POST asynchronously. Job execution never waits for a webhook.

Headers:

```
X-Relay-Event: job.completed
X-Relay-Event-Id: <stable UUID>
X-Relay-Signature: t=<unix>,v1=<hex hmac>
Content-Type: application/json
```

Signature:

```text
v1 = HMAC-SHA256(secret, "<timestamp>.<raw request body>")
```

Reject timestamps outside a short tolerance window and compare digests in constant time. The event ID is stable across delivery attempts, so receivers can deduplicate by storing processed event IDs.

## Retries

- Timeout is configurable per endpoint (1-30 seconds).
- Retryable failures: network errors, timeouts, HTTP 408/425/429, and 5xx.
- Non-retryable: other 4xx and 3xx responses.
- Backoff is exponential, capped at 300 seconds, up to the endpoint's `max_attempts` (1-10).
- Delivery status is `PENDING`, `DELIVERING`, `RETRYING`, `DELIVERED`, or `FAILED`.
- Response status and a truncated response body are retained.

## Secret rotation

`POST /api/v1/webhooks/{id}/rotate-secret` returns a new secret. The previous secret remains valid in the signature header as `v1_old` for 24 hours, allowing receivers to deploy the new secret without dropping deliveries.

## Destination security

Webhook URLs must be HTTP(S), contain no credentials or fragments, and resolve only to public addresses. Loopback, private, link-local, multicast, reserved, and unspecified addresses are rejected at registration and again before delivery. Redirects are not followed. DNS rebinding remains a residual risk; deployments should also apply egress network policy.

`RELAY_WEBHOOK_ALLOW_PRIVATE_NETWORKS=true` exists for local testing only.

## Management API

`POST/GET /api/v1/webhooks`, `GET/PATCH/DELETE /api/v1/webhooks/{id}`, `POST /api/v1/webhooks/{id}/rotate-secret`, `GET /api/v1/webhooks/{id}/deliveries`, `GET /api/v1/webhooks/deliveries/{id}`.