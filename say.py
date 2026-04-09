import sys
import json
import os
import urllib.request

port = os.environ.get("API_PORT", "3847")

text = " ".join(sys.argv[1:])
text = text.replace("\\n", "\n")
data = json.dumps({"text": text}).encode()
req = urllib.request.Request(
    f"http://localhost:{port}/api/v1/send_message",
    data=data,
    headers={"Content-Type": "application/json"},
)
try:
    with urllib.request.urlopen(req, timeout=5) as resp:
        print(resp.read().decode())
except Exception as e:
    print(f"Error: {e}", file=sys.stderr)
