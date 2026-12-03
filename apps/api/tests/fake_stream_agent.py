"""A stand-in agent for tests.

It speaks stream-json, remembers the last message, and obeys /clear.
"""

import json
import sys

memory = ""
for line in sys.stdin:
    text = json.loads(line)["message"]["content"][0]["text"]
    if text == "/clear":
        memory = ""
        reply = ""
    else:
        reply = f"saw:{text}|remembered:{memory or 'nothing'}"
        memory = text
    print(json.dumps({"type": "result", "result": reply}), flush=True)
