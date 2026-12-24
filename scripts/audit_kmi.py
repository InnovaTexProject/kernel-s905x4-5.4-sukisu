#!/usr/bin/env python3
"""Compare newly built kernel Module.symvers against stock STB vmlinux & critical vendor .ko CRCs."""
import pathlib
import sys
from collections import defaultdict

def load_symvers(path):
    d = {}
    for line in pathlib.Path(path).read_text().splitlines():
        parts = line.strip().split("\t")
        if len(parts) >= 2:
            d[parts[1]] = int(parts[0], 16)
    return d

built = load_symvers(sys.argv[1])
stock = load_symvers(sys.argv[2])
req_path = pathlib.Path(sys.argv[3])

print(f"=== Global KMI Comparison (built={len(built)} vs stock={len(stock)}) ===")
common = set(built) & set(stock)
exact = sum(1 for s in common if built[s] == stock[s])
missing_from_built = sorted(set(stock) - set(built))
print(f"  Common symbols : {len(common)}")
print(f"  Exact CRC match: {exact}/{len(common)} ({100.0*exact/max(1,len(common)):.2f}%)")
print(f"  Missing in new : {len(missing_from_built)}")

print("\n=== Critical Vendor .ko Symbol Audit ===")
by_mod = defaultdict(list)
for line in req_path.read_text().splitlines():
    parts = line.strip().split("\t")
    if len(parts) == 3:
        by_mod[parts[2]].append((parts[1], int(parts[0], 16)))

total_req = 0
total_ok = 0
total_mismatch = 0
total_missing = 0

for mod, syms in sorted(by_mod.items()):
    ok = 0
    mism = []
    miss = []
    for sym, crc in syms:
        total_req += 1
        if sym not in built:
            # Could be inter-module symbol (e.g. sprdwl_ng -> uwe5621_bsp_sdio)
            if sym in stock:
                miss.append((sym, crc))
                total_missing += 1
            else:
                ok += 1  # inter-module symbol, not from vmlinux
                total_ok += 1
        elif built[sym] == crc:
            ok += 1
            total_ok += 1
        else:
            mism.append((sym, crc, built[sym]))
            total_mismatch += 1
    print(f"  {mod:24s}: OK={ok:3d}/{len(syms):3d}  mismatch={len(mism):2d}  missing_vmlinux={len(miss):2d}")
    for sym, sc, bc in mism[:10]:
        print(f"    MISMATCH {sym}: stock=0x{sc:08x} built=0x{bc:08x}")
    for sym, sc in miss[:10]:
        print(f"    MISSING  {sym}: stock=0x{sc:08x}")

print(f"\nTOTAL vendor .ko checks: OK={total_ok}/{total_req}, mismatch={total_mismatch}, missing={total_missing}")
