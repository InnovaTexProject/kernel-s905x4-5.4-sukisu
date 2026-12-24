#!/usr/bin/env python3
"""Merge minified stb_stock.config (no '# CONFIG_... is not set' lines) onto meson64_a64_R_defconfig.
Any '=y' or '=m' option in base that is NOT in stb_stock.config and NOT in overrides is explicitly
rewritten to '# CONFIG_... is not set' so ZERO unintended ABI-breaking options (DEBUG_FS,
DMABUF_SYSFS_STATS, LOCK_EVENT_COUNTS, etc.) leak into the final .config."""
import pathlib
import sys

base_path = pathlib.Path(sys.argv[1])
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

base = parse_kv(base_path)
stock = parse_kv(stock_path)
over = parse_kv(overrides_path)

merged = {}
stripped = 0
for k, raw in base.items():
    s = raw.strip()
    if s.startswith("CONFIG_") and "=" in s:
        _, v = s.split("=", 1)
        if v in ("y", "m") and k not in stock and k not in over:
            merged[k] = f"# {k} is not set"
            stripped += 1
            continue
    merged[k] = raw

merged.update(stock)
merged.update(over)

lines = [merged[k] for k in sorted(merged)]
out_path.write_text("\n".join(lines) + "\n")
print(f"Merged strict config: base={len(base)}, stripped_base_enabled={stripped}, stock={len(stock)}, overrides={len(over)} -> total={len(lines)}")
