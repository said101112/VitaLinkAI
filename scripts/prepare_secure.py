"""Create local development credentials once. Never print or commit the API key."""

import base64
import datetime as dt
import ipaddress
import re
import secrets
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

root = Path(__file__).resolve().parents[1] / ".local-secure"
root.mkdir(mode=0o700, exist_ok=True)
if any(root.iterdir()):
    raise SystemExit("Existing credentials found. Refusing to overwrite them.")
private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
now = dt.datetime.now(dt.timezone.utc)
cert = (
    x509.CertificateBuilder()
    .subject_name(name)
    .issuer_name(name)
    .public_key(private.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now - dt.timedelta(minutes=5))
    .not_valid_after(now + dt.timedelta(days=90))
    .add_extension(
        x509.SubjectAlternativeName(
            [
                x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
            ]
        ),
        critical=False,
    )
    .sign(private, hashes.SHA256())
)
key = secrets.token_hex(32)
basic = base64.b64encode(("demo:" + key).encode()).decode()
files = {
    "localhost.crt": cert.public_bytes(serialization.Encoding.PEM),
    "localhost.key": private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ),
    "api-key.txt": key.encode(),
    "auth.conf": (
        f'map "$http_x_api_key:$http_authorization" $authorized {{\n'
        f'    default 0;\n    "~^{key}:$" 1;\n'
        f'    "~^:Basic {re.escape(basic)}$" 1;\n}}\n'
    ).encode(),
}
for filename, data in files.items():
    path = root / filename
    path.touch(mode=0o600, exist_ok=False)
    path.write_bytes(data)
