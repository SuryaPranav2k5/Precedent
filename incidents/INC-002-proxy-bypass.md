---
id: INC-002
title: "Axios Proxy Bypass Interceptor Security Vulnerability"
date: "2026-08-10"
severity: "high"
affected_files:
  - "lib/helpers/shouldBypassProxy.js"
root_cause: "Simplifying wildcard domain regex in shouldBypassProxy bypassed corporate proxy rules during internal API routing."
summary: "Simplifying wildcard pattern matching in lib/helpers/shouldBypassProxy.js caused internal credentials to leak to external endpoints."
---

# Incident Postmortem: Axios Proxy Bypass Interceptor Vulnerability

## Summary
On 2026-08-10, an edit attempted to simplify URL host parsing in `lib/helpers/shouldBypassProxy.js`. This disabled wildcard IP subnet checks, routing internal requests outside the protected proxy tunnel.

## Root Cause
Removing strict domain regex matching and fallback checks in `shouldBypassProxy.js`.

## Corrective Action
Any edit to `lib/helpers/shouldBypassProxy.js` MUST preserve strict URL host parsing and subnet regex validation.
