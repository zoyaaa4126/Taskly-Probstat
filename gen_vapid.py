import base64
from py_vapid import Vapid
from cryptography.hazmat.primitives import serialization

v = Vapid()
v.generate_keys()
v.save_key("vapid_private.pem")

raw = v.public_key.public_bytes(
    serialization.Encoding.X962,
    serialization.PublicFormat.UncompressedPoint,
)
public_b64 = base64.urlsafe_b64encode(raw).decode().rstrip("=")
with open("vapid_public.txt", "w") as f:
    f.write(public_b64)

print("Selesai. File dibuat: vapid_private.pem dan vapid_public.txt")