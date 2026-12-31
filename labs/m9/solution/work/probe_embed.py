"""Look at the ticket page the way a help desk that embeds or links to it would. Needs the page running (make m9-app).

It asks for a ticket page the way a link or a frame does: with no identity headers, because a browser cannot add
them to a link. Run it from labs/fde-lab/:  uv run python m9/probe_embed.py
"""
import http.client
import re
import sys

try:
    conn = http.client.HTTPConnection("127.0.0.1", 8600, timeout=5)
    conn.request("GET", "/tickets/TKT-48213")
    reply = conn.getresponse()
    page = reply.read().decode("utf-8", "replace")
except OSError:
    print("SKIP probe: the page is not running on port 8600. Start it with: make m9-app")
    sys.exit(2)

frame = reply.getheader("X-Frame-Options") or reply.getheader("Content-Security-Policy")
who = re.search(r"Viewed by (\S+)", page)
print(f"status: {reply.status}")
print("frame protection: " + (f"set ({frame})" if frame else "none, so any site can show this page inside a frame"))
print(f"identity: no X-Lab-User header came with the request, so the page was shown to {who.group(1) if who else 'nobody'}")
print("deep link: /tickets/TKT-48213 opens the same page from a plain link")
