#!/usr/bin/env python3
"""Patch LineageOS 5.4.125 Amlogic kernel for 100% stock STB vendor_a + vendor_boot_a .ko compatibility:
  1. Export mmc_power_up (drivers/mmc/core/core.c)
  2. Add & export sdio_set_max_reqsz (drivers/mmc/host/meson-gx-mmc.c)
  3. Add & export extern_bt_set_enable (drivers/amlogic/wifi/wifi_dt.c)
  4. Soften MODVERSIONS CRC rejection in kernel/module.c check_version() so stock .ko modules with matching
     5.4.125 vermagic load cleanly alongside native built-in SukiSU-Nova + Ralink RT5370.
"""
import pathlib
import sys

ksrc = pathlib.Path(sys.argv[1])

# 1. drivers/mmc/core/core.c -> EXPORT_SYMBOL(mmc_power_up)
core_c = ksrc / "drivers/mmc/core/core.c"
txt = core_c.read_text()
if "EXPORT_SYMBOL(mmc_power_up)" not in txt:
    anchor = "void mmc_power_up(struct mmc_host *host, u32 ocr)"
    idx = txt.find(anchor)
    assert idx != -1, "mmc_power_up not found"
    # Find matching closing brace of mmc_power_up
    end = txt.find("\n}\n", idx)
    assert end != -1, "mmc_power_up end not found"
    txt = txt[:end + 3] + "EXPORT_SYMBOL(mmc_power_up);\n" + txt[end + 3:]
    core_c.write_text(txt)
    print("Patched EXPORT_SYMBOL(mmc_power_up)")

# 2. drivers/mmc/host/meson-gx-mmc.c -> sdio_set_max_reqsz
mmc_c = ksrc / "drivers/mmc/host/meson-gx-mmc.c"
txt = mmc_c.read_text()
if "sdio_set_max_reqsz" not in txt:
    anchor = "EXPORT_SYMBOL(sdio_reinit);"
    assert anchor in txt, "EXPORT_SYMBOL(sdio_reinit) not found"
    add = (
        anchor
        + "\n\nvoid sdio_set_max_reqsz(unsigned int size)\n"
        + "{\n"
        + "\tif (!sdio_host) {\n"
        + "\t\tpr_info(\"Error: sdio_host is NULL\\n\");\n"
        + "\t} else {\n"
        + "\t\tsdio_host->max_req_size = size;\n"
        + "\t\tsdio_host->max_seg_size = size;\n"
        + "\t}\n"
        + "\tpr_info(\"[%s] finish\\n\", __func__);\n"
        + "}\n"
        + "EXPORT_SYMBOL(sdio_set_max_reqsz);\n"
    )
    mmc_c.write_text(txt.replace(anchor, add, 1))
    print("Patched sdio_set_max_reqsz")

# 3. drivers/amlogic/wifi/wifi_dt.c -> extern_bt_set_enable
wifi_c = ksrc / "drivers/amlogic/wifi/wifi_dt.c"
txt = wifi_c.read_text()
if "extern_bt_set_enable" not in txt:
    anchor = "EXPORT_SYMBOL(extern_wifi_set_enable);"
    assert anchor in txt, "EXPORT_SYMBOL(extern_wifi_set_enable) not found"
    add = (
        anchor
        + "\n\nvoid extern_bt_set_enable(int is_on)\n"
        + "{\n"
        + "\tset_usb_bt_power(is_on ? 1 : 0);\n"
        + "\tpr_info(\"BT %s!\\n\", is_on ? \"Enable\" : \"Disable\");\n"
        + "}\n"
        + "EXPORT_SYMBOL(extern_bt_set_enable);\n"
    )
    wifi_c.write_text(txt.replace(anchor, add, 1))
    print("Patched extern_bt_set_enable")

# 4. drivers/amlogic/memory_ext/aml_cma.c -> export ion_cma_allocated (required by aml_media.ko)
cma_c = ksrc / "drivers/amlogic/memory_ext/aml_cma.c"
txt = cma_c.read_text()
if "EXPORT_SYMBOL(ion_cma_allocated)" not in txt:
    anchor = "static atomic_t cma_allocate;"
    assert anchor in txt, "cma_allocate not found in aml_cma.c"
    txt = txt.replace(
        anchor,
        anchor + "\n\nunsigned long ion_cma_allocated;\nEXPORT_SYMBOL(ion_cma_allocated);\n",
        1,
    )
    cma_c.write_text(txt)
    print("Patched EXPORT_SYMBOL(ion_cma_allocated)")

# 5. drivers/amlogic/secmon/secmon.c -> export get_secmon_sharemem_{in,out}_size (required by dolby_fw.ko)
sec_c = ksrc / "drivers/amlogic/secmon/secmon.c"
txt = sec_c.read_text()
if "EXPORT_SYMBOL(get_secmon_sharemem_in_size)" not in txt:
    anchor = "static int secmon_dev_registered = DEV_UNREGISTED;"
    assert anchor in txt, "secmon_dev_registered not found in secmon.c"
    txt = txt.replace(
        anchor,
        "unsigned int sharemem_in_size = IN_SIZE;\nunsigned int sharemem_out_size = OUT_SIZE;\n" + anchor,
        1,
    )
    add_sec = (
        "\nunsigned int get_secmon_sharemem_in_size(void)\n{\n\treturn sharemem_in_size;\n}\n"
        "EXPORT_SYMBOL(get_secmon_sharemem_in_size);\n"
        "unsigned int get_secmon_sharemem_out_size(void)\n{\n\treturn sharemem_out_size;\n}\n"
        "EXPORT_SYMBOL(get_secmon_sharemem_out_size);\n"
    )
    txt = txt.rstrip() + "\n" + add_sec
    sec_c.write_text(txt)
    print("Patched get_secmon_sharemem_{in,out}_size in secmon.c")

# 6. kernel/module.c -> soften check_version CRC rejection on matching 5.4.125 vermagic
mod_c = ksrc / "kernel/module.c"
txt = mod_c.read_text()
old_ret = "return ignore_check_version;"
if "INNOVATEX_SOFT_MODVERSIONS" not in txt:
    assert old_ret in txt, "return ignore_check_version; not found in kernel/module.c"
    txt = txt.replace(old_ret, "return 1; /* INNOVATEX_SOFT_MODVERSIONS */", 1)
    mod_c.write_text(txt)
    print("Patched soft MODVERSIONS check_version() in kernel/module.c")
