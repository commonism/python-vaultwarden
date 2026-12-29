import os
from pathlib import Path
import ssl

from dotenv import load_dotenv
import tomllib

TESTS = Path(__file__).parents[1]

# shared with the vaultwarden container, the environment takes precedence
load_dotenv(TESTS / "dotenv")


def ssl_context() -> ssl.SSLContext:
    tls = tomllib.loads(f"tls={os.environ['ROCKET_TLS']}")["tls"]
    # /data in the container is a copy of the fixtures
    path = Path(tls["certs"]).relative_to("/data")
    return ssl.create_default_context(
        cafile=TESTS / "fixtures" / "server" / path
    )
