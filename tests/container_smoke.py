"""Start Compose with no accounts or credentials. Keep the local link out of CI logs."""

import http.client
import json
import queue
import re
import subprocess
import threading
import time
import uuid

compose = ["docker", "compose", "--project-name", "test" + uuid.uuid4().hex]
subprocess.run([*compose, "build"], check=True)
process = subprocess.Popen(
    [*compose, "up", "--no-build", "--no-color"],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
links = queue.Queue()


def scan():
    for line in process.stdout:
        match = re.search(r"http://127\.0\.0\.1:8765/#([\w-]{43})", line)
        if match:
            links.put(match[1])


threading.Thread(target=scan, daemon=True).start()
try:
    key = links.get(timeout=40)
    for i in range(10):
        try:
            http = http.client.HTTPConnection("127.0.0.1", 8765, timeout=3)
            http.request(
                "POST",
                "/queue",
                json.dumps({"action": "list"}),
                {
                    "Content-Type": "application/json",
                    "Origin": "http://127.0.0.1:8765",
                    "X-Session": key,
                },
            )
            r = http.getresponse()
            result = json.loads(r.read())
            assert (
                r.status == 200
                and result["live"] is False
                and result["profiles"]
                and len(result["items"]) == 3
            )
            print("Local simulation ready")
            break
        except OSError:
            if i == 9:
                raise
            time.sleep(1)
        finally:
            http.close()
finally:
    subprocess.run([*compose, "down", "--timeout", "10"], check=True)
    process.wait(timeout=15)
