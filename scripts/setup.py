import secrets
from pathlib import Path

with Path(".env").open("x") as f:
    for line in Path(".env.example").read_text().splitlines():
        print(line + (secrets.token_hex(32) if line.endswith("=") else ""), file=f)
