# "Browser: Connected (4)" with no browsers open: Item 0 findings

Method: the server now logs every WebSocket client on connect and
disconnect (time, output, kind in-app/external, peer address and
port, resolved local process for loopback peers, user agent). The
app was started with nothing else listening on 8765/8766 and no
browser processes of ours running.

## What the 4 connections are

Real app start (`python debug.py`, offscreen): exactly 2 clients,
both `kind=app`, QtWebEngine user agent, loopback, output 1 — the
SCRIPTURE tab's live and preview DisplayViews.

Forcing every tab to load (scripted MainWindow, same server
thread the service manager starts): switching to SCRIPTURE adds 2
more app clients on output 1 (total 4), all from the same python
process. The startup shell's preview pair stays connected after
the lazy real tab loads its own pair, so the count reaches 4 with
zero external browsers. Loading the remaining tabs added at most
one further app client. No external, leftover-test, or
double-counted reconnect sockets were involved; every connection
is an in-app view counted by `get_connected_client_count`, which
then fed the status label verbatim ("Browser: Connected (4)").

Process resolution worked for most loopback peers
(`61930/python`); one peer port resolved to no owner (best-effort
/proc scan), which does not affect identification by user agent
and `client=app`.

## Can other machines connect?

Yes. `core/websocket_server.py` binds `0.0.0.0:8765` (WebSocket)
and `0.0.0.0:8766` (HTTP display files + health), with no auth.
Any LAN host can open an OBS browser source against it; loopback
is not required. (Noted for the report only; Item 1 changes only
the count, not who may connect.)
