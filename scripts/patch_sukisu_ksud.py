#!/usr/bin/env python3
"""Inject bulletproof auto-install ksud into SukiSU-Nova KERNEL_SU_RC."""
import pathlib
import sys

ksud_rc_file = pathlib.Path(sys.argv[1])
text = ksud_rc_file.read_text()

anchor = '"    exec u:r:" KERNEL_SU_DOMAIN ":s0 root -- " KSUD_PATH " post-fs-data\\n"'
auto_install = (
    '"    mkdir /data/adb 0700 root root\\n"\n'
    '\t"    exec u:r:" KERNEL_SU_DOMAIN ":s0 root -- /system/bin/sh -c '
    '\\\"if [ ! -x /data/adb/ksud ] && [ -f /system/etc/ksud.gz ]; then '
    'mkdir -p /data/adb/ksu/bin && /system/bin/toybox gzip -dc /system/etc/ksud.gz > /data/adb/ksud '
    '&& chmod 0755 /data/adb/ksud; fi\\\"\\n"\n'
    '\t' + anchor
)

if "/system/etc/ksud.gz" in text:
    print("ksud auto-install already patched.")
    sys.exit(0)

if anchor not in text:
    print(f"ERROR: anchor not found in {ksud_rc_file}")
    sys.exit(1)

new_text = text.replace(anchor, auto_install, 1)
ksud_rc_file.write_text(new_text)
print(f"Patched ksud auto-install into {ksud_rc_file}")
