# OrbitConnect VPN Troubleshooting Guide

*Synthetic document created for the EnterpriseMind AI demo. Orbitra Solutions is a fictional company.*

Owner: IT Network Operations. Version 3.1, updated 20 February 2025.

## Overview

OrbitConnect is the company VPN client. It is required to access internal systems from outside the office network. The primary gateway is vpn-in.orbitra.example and the backup gateway is vpn-sg.orbitra.example.

## Before You Start

1. Confirm that your internet connection works by opening a public website.
2. Make sure your laptop date and time are set automatically.
3. Restart the OrbitConnect client from the system tray.

## Common Error Codes

### Error VPN-809: Connection could not be established

Cause: the network you are on blocks the UDP ports 500 and 4500 used by IPsec, which is common on hotel and airport Wi-Fi.

Resolution: open OrbitConnect settings, change the protocol from IPsec to SSL mode, and reconnect. SSL mode uses TCP port 443.

### Error VPN-691: Authentication failed

Cause: your password has expired, was typed incorrectly, or the multi-factor authentication (MFA) prompt was not approved within 60 seconds.

Resolution: check whether your password has expired and reset it if needed using the Password Reset Procedure, then reconnect and approve the MFA prompt promptly.

### Error VPN-720: No IP address assigned

Cause: the VPN gateway could not assign an address, usually because of a stale virtual network adapter.

Resolution: disconnect, restart the laptop, and try again. If the problem persists, run "Reset VPN adapter" from the Company Portal app.

### Error VPN-1001: Device certificate expired

Cause: device certificates are valid for 12 months.

Resolution: open the Company Portal app, choose "Renew device certificate", and restart the laptop. If renewal fails, raise a P3 ticket in OrbitDesk.

## Slow VPN Performance

Switch to the gateway closest to you, close large downloads, and avoid streaming video over the VPN. Split tunnelling is disabled by security policy and must not be bypassed.

## When to Raise a Ticket

Raise an OrbitDesk ticket if the problem continues after following this guide. Include the error code, the gateway you used, and the time of the failure.
