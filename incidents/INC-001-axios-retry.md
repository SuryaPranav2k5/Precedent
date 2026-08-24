---
id: INC-001
title: "Axios Request Interceptor Crash on Retry"
date: "2026-08-01"
severity: "high"
affected_files:
  - "src/api/http_client.py"
  - "auth.py"
root_cause: "Removing exponential backoff retry interceptor caused cascading failures under network timeouts."
summary: "Deleting exponential backoff retry in http_client/auth.py caused infinite retry loops and rate limiting during outage."
---

# Incident Postmortem: Axios Request Interceptor Crash on Retry

## Summary
On 2026-08-01, an edit removed the retry delay logic in authentication requests (`auth.py` and `src/api/http_client.py`). This led to an API request storm that exhausted connection pools.

## Root Cause
Removing backoff jitter interceptors caused immediate retries without exponential backoff.

## Corrective Action
All authentication and API request handlers MUST retain exponential backoff retry headers.
