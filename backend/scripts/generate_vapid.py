from __future__ import annotations

import base64
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization


def generate_vapid_keys() -> tuple[str, str]:
    """Generate NIST P-256 EC keypair encoded in URL-safe base64 for Web Push VAPID."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    priv_num = private_key.private_numbers().private_value
    priv_bytes = priv_num.to_bytes(32, "big")
    pub_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    priv_b64 = base64.urlsafe_b64encode(priv_bytes).rstrip(b"=").decode("ascii")
    pub_b64 = base64.urlsafe_b64encode(pub_bytes).rstrip(b"=").decode("ascii")
    return pub_b64, priv_b64


def write_to_env(env_path: Path, public_key: str, private_key: str) -> None:
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()
    else:
        example = env_path.parent / ".env.example"
        if example.exists():
            lines = example.read_text(encoding="utf-8").splitlines()

    updated: list[str] = []
    seen_pub = False
    seen_priv = False
    for line in lines:
        if line.startswith("VAPID_PUBLIC_KEY="):
            updated.append(f"VAPID_PUBLIC_KEY={public_key}")
            seen_pub = True
        elif line.startswith("VAPID_PRIVATE_KEY="):
            updated.append(f"VAPID_PRIVATE_KEY={private_key}")
            seen_priv = True
        else:
            updated.append(line)

    if not seen_pub:
        updated.append(f"VAPID_PUBLIC_KEY={public_key}")
    if not seen_priv:
        updated.append(f"VAPID_PRIVATE_KEY={private_key}")

    env_path.write_text("\n".join(updated) + "\n", encoding="utf-8")


if __name__ == "__main__":
    backend_dir = Path(__file__).resolve().parent.parent
    env_file = backend_dir / ".env"
    pub, priv = generate_vapid_keys()
    write_to_env(env_file, pub, priv)
    print(f"VAPID keys generated and written to {env_file.name} (never commit .env).")
