# Engineering API Design Guidelines

*Synthetic document created for the EnterpriseMind AI demo. Orbitra Solutions is a fictional company.*

Owner: Platform Engineering. Version 2.4, updated 25 January 2025.

## General Principles

All new services expose REST APIs that use JSON over HTTPS. Resource names are plural nouns in kebab-case, for example /v1/leave-requests.

## Versioning

The major version is part of the URL path (/v1, /v2). Breaking changes require a new major version, and the previous version must remain available for at least 6 months after the deprecation notice.

## Authentication

Services authenticate callers with OAuth 2.0 bearer tokens issued by the internal identity provider. Service-to-service calls use the client-credentials flow. API keys are not permitted for new services.

## Error Format

Errors return an appropriate HTTP status code and a JSON body with the fields code, message and request_id. Stack traces must never be returned to clients.

```json
{"code": "LEAVE_BALANCE_INSUFFICIENT", "message": "Requested days exceed available balance.", "request_id": "c1f3..."}
```

## Pagination

List endpoints use cursor-based pagination with the parameters limit (default 20, maximum 100) and cursor. Offset pagination is not allowed for tables that can exceed 10,000 rows.

## Rate Limiting

Every public endpoint is rate limited. Responses include the headers X-RateLimit-Limit, X-RateLimit-Remaining and Retry-After when a client is throttled with status 429.

## Code Review and Release

Every pull request needs 2 approvals, including one from a code owner. Services must have automated tests in CI, and coverage must not decrease. Production releases happen through the deployment pipeline only; manual changes in production are prohibited.

## Observability

Each request is logged with a request_id. Services export latency, error-rate and throughput metrics, and propagate trace context headers to downstream calls.
