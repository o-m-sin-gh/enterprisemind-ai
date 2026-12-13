# Security Incident Response Runbook

*Synthetic document created for the EnterpriseMind AI demo. Orbitra Solutions is a fictional company.*

Classification: Confidential. Audience: Security Operations Centre and IT incident responders only.
Owner: Information Security. Version 1.8, updated 14 February 2025.

## Roles

- Incident Commander: the on-call SOC lead, who owns decisions and communication.
- Technical Lead: the engineer coordinating containment and recovery.
- Communications Lead: a member of Corporate Communications for SEV1 incidents.
- Legal Liaison: the Data Protection Office, engaged for any incident involving personal data.

## Phase 1: Detection and Triage

1. Acknowledge the alert or report within 15 minutes.
2. Assign a severity from SEV1 to SEV4 using the Incident Reporting Procedure.
3. Open an incident case and a dedicated incident chat channel.

## Phase 2: Containment

- Isolate affected endpoints through the endpoint detection and response console.
- Disable compromised accounts and revoke active sessions and tokens.
- Block malicious domains and IP addresses at the secure web gateway.
- Preserve volatile evidence (memory capture) before rebooting any system.

## Phase 3: Eradication and Recovery

Remove malware, rotate credentials and secrets that may have been exposed, and restore systems from known-good backups. Restored systems are monitored closely for 72 hours.

## Phase 4: Notification

For SEV1 incidents the Chief Information Security Officer is informed within 30 minutes. Where personal data is involved, the Data Protection Office assesses regulatory notification obligations without delay. CERT-In reportable incidents must be reported within 6 hours of being noticed.

## Phase 5: Post-Incident Review

A blameless post-incident review is held within 5 working days of closure. Action items are tracked in OrbitDesk with named owners and due dates.

## Emergency Contacts

SOC hotline: extension 7110. On-call CISO delegate: via the paging system, group "sec-oncall".
