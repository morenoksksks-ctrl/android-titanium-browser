#!/usr/bin/env python3
# Titanium+ : adapts Titanium's args.gn for the free GitHub runners.
# Usage: args.py <out/Default/args.gn> <arm64|x64>
import re
import sys

path, arch = sys.argv[1], sys.argv[2]
assert arch in ("arm64", "x64"), arch
text = open(path).read()

overrides = {
    "target_cpu": f'"{arch}"',
    # Own package name, so it installs next to (not over) Titanium.
    "chrome_public_manifest_package": '"app.titanium.plus"',
    # Official builds use LTO/PGO and take far too long on 4 cores.
    "is_official_build": "false",
    "symbol_level": "0",
    "blink_symbol_level": "0",
    "v8_symbol_level": "0",
    "generate_linker_map": "false",
    "treat_warnings_as_errors": "false",
    "android_static_analysis": '"off"',
    "dcheck_always_on": "false",
}
for key, value in overrides.items():
    line = f"{key} = {value}"
    text, n = re.subn(rf"^{key}\s*=.*$", line, text, flags=re.M)
    if n == 0:
        text += f"\n{line}"
open(path, "w").write(text.rstrip() + "\n")
print(open(path).read())
