# VPN and Network Access

## Who gets VPN access
All employees get VPN access on their first day. VPN is **mandatory** whenever you reach internal systems from outside an office network. Personal devices may not connect to the VPN; use the company laptop.

## Connecting
Install the VPN client from the software portal, sign in with your company account, and complete the **MFA push** on your registered phone. Sessions expire after **12 hours** and require a fresh MFA push.

## Common fixes for a dropping connection
If the VPN disconnects repeatedly, work through these steps in order:
1. Switch from Wi-Fi to a wired connection, or move closer to the access point.
2. Restart the VPN client and sign in again.
3. Check that your device clock is set to automatic time; a clock drift over 2 minutes breaks MFA.
4. Disable any other active VPN or proxy on the device.
5. Update the VPN client to the latest version from the software portal.

If the connection still drops after these steps, raise an IT ticket with category `network` and attach the client log. The service desk targets a first response within **4 business hours** for network tickets.

## Split tunnelling
Split tunnelling is enabled by default: general internet traffic does not go through the VPN, only internal ranges. Do not attempt to change split-tunnel routes.

## Working from a public network
On hotel, airport or cafe Wi-Fi, always connect the VPN before opening any internal tool. Never approve an unexpected MFA push: report it to Security immediately, because an unexpected push means someone else has your password.
