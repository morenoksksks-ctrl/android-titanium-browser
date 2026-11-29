#!/usr/bin/env python3
# Titanium+ : downloads the latest uBlock Origin (full, Manifest V2 build for
# Chromium) and packs it as a signed CRX3 so it can be bundled with the
# browser like Titanium's own extension.
#
# Usage:
#   bundle_ubo.py <out.crx> --key <private_key.pem> [--zip <ubo.chromium.zip>]
#
# Without --zip the latest release is downloaded from GitHub
# (gorhill/uBlock, asset uBlock0_<version>.chromium.zip).
# The private key fixes the extension ID, so it must stay the same between
# builds (store it as the UBO_CRX_KEY secret).

import argparse
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile


def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def field_bytes(number, payload):
    return varint((number << 3) | 2) + varint(len(payload)) + payload


def latest_ubo_zip():
    req = urllib.request.Request(
        "https://api.github.com/repos/gorhill/uBlock/releases/latest",
        headers={"Accept": "application/vnd.github+json"},
    )
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    release = json.load(urllib.request.urlopen(req))
    for asset in release["assets"]:
        if asset["name"].endswith(".chromium.zip"):
            print(f"uBlock Origin {release['tag_name']}: {asset['name']}")
            return urllib.request.urlopen(asset["browser_download_url"]).read()
    sys.exit("uBlock Origin chromium zip not found in latest release")


def normalize_zip(data):
    """Repacks the release zip so manifest.json sits at the archive root."""
    src = zipfile.ZipFile(io.BytesIO(data))
    names = [n for n in src.namelist() if not n.endswith("/")]
    manifests = sorted((n for n in names if n.endswith("manifest.json")), key=len)
    if not manifests:
        sys.exit("manifest.json not found in zip")
    prefix = manifests[0][: -len("manifest.json")]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in names:
            if name.startswith(prefix):
                dst.writestr(name[len(prefix):], src.read(name))
    version = json.loads(src.read(manifests[0]))["version"]
    return out.getvalue(), version


def pack_crx3(zip_data, key_path):
    pub_der = subprocess.run(
        ["openssl", "pkey", "-in", key_path, "-pubout", "-outform", "DER"],
        check=True, capture_output=True,
    ).stdout
    crx_id = hashlib.sha256(pub_der).digest()[:16]
    signed_header_data = field_bytes(1, crx_id)  # SignedData.crx_id
    to_sign = (
        b"CRX3 SignedData\x00"
        + struct.pack("<I", len(signed_header_data))
        + signed_header_data
        + zip_data
    )
    with tempfile.NamedTemporaryFile() as f:
        f.write(to_sign)
        f.flush()
        signature = subprocess.run(
            ["openssl", "dgst", "-sha256", "-sign", key_path, f.name],
            check=True, capture_output=True,
        ).stdout
    proof = field_bytes(1, pub_der) + field_bytes(2, signature)  # AsymmetricKeyProof
    header = field_bytes(2, proof) + field_bytes(10000, signed_header_data)  # CrxFileHeader
    crx = b"Cr24" + struct.pack("<II", 3, len(header)) + header + zip_data
    ext_id = "".join(chr(97 + (b >> 4)) + chr(97 + (b & 15)) for b in crx_id)
    return crx, ext_id


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--key", required=True)
    parser.add_argument("--zip")
    args = parser.parse_args()
    data = open(args.zip, "rb").read() if args.zip else latest_ubo_zip()
    zip_data, version = normalize_zip(data)
    crx, ext_id = pack_crx3(zip_data, args.key)
    with open(args.out, "wb") as f:
        f.write(crx)
    print(f"{args.out}: id {ext_id}, version {version}, {len(crx)} bytes")


if __name__ == "__main__":
    main()
