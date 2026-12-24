#!/usr/bin/env python3
"""Merge minified stb_stock.config (no '# CONFIG_... is not set' lines) onto a full allnoconfig base.
Guarantees olddefconfig does NOT silently enable 233 unintended 'default y' options that break KMI ABI."""
import pathlib
import sys

allno_path = pathlib.Path(sys.argv[1])
stock_path = pathlib.Path(sys.argv[2])
overrides_path = pathlib.Path(sys.argv[3])
out_path = pathlib.Path(sys.argv[4])

def parse_kv(path):
    kv = {}
    for raw in path.read_text().splitlines():
        s = raw.strip()
        if s.startswith("CONFIG_") and "=" in s:
            k, v = s.split("=", 1)
            kv[k] = raw
        elif s.startswith("# CONFIG_") and s.endswith(" is not set"):
            k = s[2:-11]
            kv[k] = raw
    return kv

base = parse_kv(allno_path)
stock = parse_kv(stock_path)
over = parse_kv(overrides_path)

# Overlay stock onto allnoconfig, then explicit overrides on top
merged = dict(base)
merged.update(stock)
merged.update(over)

lines = [merged[k] for k in sorted(merged)]
out_path.write_text("\n".join(lines) + "\n")
print(f"Merged strict config: base(allno)={len(base)}, stock={len(stock)}, overrides={len(over)} -> total={len(lines)}")
