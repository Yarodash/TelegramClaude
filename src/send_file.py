import os
import sys
import urllib.request

port = os.environ.get("API_PORT", "3847")

if len(sys.argv) < 2:
    print("Usage: python send_file.py <file_path>", file=sys.stderr)
    sys.exit(1)

file_path = " ".join(sys.argv[1:])

boundary = "----FormBoundary7MA4YWxkTrZu0gW"
with open(file_path, "rb") as f:
    file_data = f.read()

import os
filename = os.path.basename(file_path)

body = (
    f"--{boundary}\r\n"
    f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
    f"Content-Type: application/octet-stream\r\n\r\n"
).encode() + file_data + f"\r\n--{boundary}--\r\n".encode()

req = urllib.request.Request(
    f"http://localhost:{port}/api/v1/send_file",
    data=body,
    headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
)
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        print(resp.read().decode())
except Exception as e:
    print(f"Error: {e}", file=sys.stderr)
