#!/usr/bin/env python3
"""Patch LineageOS 5.4.125 Amlogic kernel (93687fbe73a1) for 100% stock STB compatibility:
  1. Export mmc_power_up & mmc_power_off (drivers/mmc/core/core.c)
  2. Apply upstream Amlogic ohm eMMC HS200/HS400 cmd-window scan fix (f742b7a390) + caps2_quirks (18e6c4626e)
     and export sdio_set_max_reqsz (drivers/mmc/host/meson-gx-mmc.c, include/linux/amlogic/aml_sd.h)
  3. Add & export extern_bt_set_enable (drivers/amlogic/wifi/wifi_dt.c)
  4. Export ion_cma_allocated (drivers/amlogic/memory_ext/aml_cma.c)
  5. Apply upstream secmon inout_size_func SMC 0x8200002a fix (2479cd2a7f) & export get_secmon_sharemem_{in,out}_size
  6. Fix USB2 PHY portnum off-by-one check (drivers/amlogic/usb/usb2phy/phy-aml-new-usb2-v2.c)
  7. Soften MODVERSIONS CRC rejection in kernel/module.c check_version() on matching 5.4.125 vermagic
"""
import pathlib
import sys

ksrc = pathlib.Path(sys.argv[1])


def must_replace(txt: str, old: str, new: str, label: str, count: int = 1) -> str:
    assert old in txt, f"Anchor not found for {label}: {old!r}"
    return txt.replace(old, new, count)


# 1. drivers/mmc/core/core.c -> EXPORT_SYMBOL(mmc_power_up) & EXPORT_SYMBOL(mmc_power_off)
core_c = ksrc / "drivers/mmc/core/core.c"
txt = core_c.read_text()
for fn in ("mmc_power_up", "mmc_power_off"):
    exp = f"EXPORT_SYMBOL({fn});"
    if exp not in txt:
        anchor = f"void {fn}(struct mmc_host *host"
        idx = txt.find(anchor)
        assert idx != -1, f"{fn} not found"
        end = txt.find("\n}\n", idx)
        assert end != -1, f"{fn} end not found"
        txt = txt[:end + 3] + exp + "\n" + txt[end + 3:]
        print(f"Patched {exp}")
core_c.write_text(txt)

# 2a. include/linux/amlogic/aml_sd.h -> EMMC_CMD_WIN_MAX_SIZE (f742b7a390)
sd_h = ksrc / "include/linux/amlogic/aml_sd.h"
txt = sd_h.read_text()
if "EMMC_CMD_WIN_MAX_SIZE" not in txt:
    txt = must_replace(
        txt,
        "#define SD_EMMC_FIXED_ADJ_HS200\n",
        "#define SD_EMMC_FIXED_ADJ_HS200\n#define EMMC_CMD_WIN_MAX_SIZE\t50\n",
        "EMMC_CMD_WIN_MAX_SIZE",
    )
    sd_h.write_text(txt)
    print("Patched EMMC_CMD_WIN_MAX_SIZE in aml_sd.h")

# 2b. drivers/mmc/host/meson-gx-mmc.c -> f742b7a390 + 18e6c4626e + sdio_set_max_reqsz
mmc_c = ksrc / "drivers/mmc/host/meson-gx-mmc.c"
txt = mmc_c.read_text()
if "EMMC_CMD_WIN_MAX_SIZE" not in txt:
    txt = must_replace(txt, "\tdata.timeout_ns = 10000000;\n", "\tdata.timeout_ns = 2048000000;\n", "cali_v3 timeout")
    txt = must_replace(txt, "\tdata.timeout_ns = 4000000;\n", "\tdata.timeout_ns = 2048000000;\n", "single_read_scan timeout")
    txt = must_replace(
        txt,
        "static u32 emmc_search_cmd_delay(char *str, int repeat_times)",
        "static u32 emmc_search_cmd_delay(char *str, int repeat_times, u32 *p_size)",
        "emmc_search_cmd_delay sig",
    )
    txt = must_replace(
        txt,
        "\tcmd_delay =\t (best_start + best_size / 2) << 24;\n\tpr_info(\"best_start 0x%x, best_size %d\\n\",",
        "\tcmd_delay =\t (best_start + best_size / 2) << 24;\n\tif (p_size)\n\t\t*p_size = best_size;\n\tpr_info(\"best_start 0x%x, best_size %d\\n\",",
        "emmc_search_cmd_delay body",
    )
    txt = must_replace(
        txt,
        "static u32 scan_emmc_cmd_win(struct mmc_host *mmc, int send_status)",
        "static u32 scan_emmc_cmd_win(struct mmc_host *mmc, int send_status, u32 *pcmd_size)",
        "scan_emmc_cmd_win sig",
    )
    txt = must_replace(
        txt,
        "\tif (mmc->capacity)\n\t\tcapacity = mmc->capacity;\n\n",
        "",
        "scan_emmc_cmd_win capacity",
    )
    txt = must_replace(
        txt,
        "\t\t\tif (send_status)\n"
        "\t\t\t\terr = emmc_send_cmd(mmc, MMC_SEND_STATUS,\n"
        "\t\t\t\t\t\t    1 << 16,\n"
        "\t\t\t\t\t\t    MMC_RSP_R1 | MMC_CMD_AC);\n"
        "\t\t\telse\n"
        "\t\t\t\terr = single_read_scan(mmc,\n"
        "\t\t\t\t\t\t       MMC_READ_SINGLE_BLOCK,\n"
        "\t\t\t\t\t\t       host->blk_test, 512, 1,\n"
        "\t\t\t\t\t\t       offset);\n",
        "\t\t\tif (send_status) {\n"
        "\t\t\t\terr = emmc_send_cmd(mmc, MMC_SEND_STATUS,\n"
        "\t\t\t\t\t\t    1 << 16,\n"
        "\t\t\t\t\t\t    MMC_RSP_R1 | MMC_CMD_AC);\n"
        "\t\t\t} else {\n"
        "\t\t\t\terr = single_read_scan(mmc,\n"
        "\t\t\t\t\t\t       MMC_READ_SINGLE_BLOCK,\n"
        "\t\t\t\t\t\t       host->blk_test, 512, 1,\n"
        "\t\t\t\t\t\t       offset);\n"
        "\t\t\t\temmc_send_cmd(mmc, MMC_STOP_TRANSMISSION,\n"
        "\t\t\t\t\t\t    0,\n"
        "\t\t\t\t\t\t    MMC_RSP_R1 | MMC_CMD_AC);\n"
        "\t\t\t\temmc_send_cmd(mmc, MMC_SEND_STATUS,\n"
        "\t\t\t\t\t\t    1 << 16,\n"
        "\t\t\t\t\t\t    MMC_RSP_R1 | MMC_CMD_AC);\n"
        "\t\t\t}\n",
        "scan_emmc_cmd_win cmd12",
    )
    txt = must_replace(
        txt,
        "\tcmd_delay = emmc_search_cmd_delay(str, repeat_times);",
        "\tcmd_delay = emmc_search_cmd_delay(str, repeat_times, pcmd_size);",
        "scan_emmc_cmd_win call",
    )
    txt = must_replace(txt, "\tscan_emmc_cmd_win(mmc, 1);", "\tscan_emmc_cmd_win(mmc, 1, NULL);", "emmc_scan_cmd_win call")
    txt = must_replace(
        txt,
        "static void set_emmc_cmd_delay(struct mmc_host *mmc, int send_status)\n"
        "{\n"
        "\tstruct meson_host *host = mmc_priv(mmc);\n"
        "\tu32 delay2 = readl(host->regs + SD_EMMC_DELAY2);\n"
        "\tu32 cmd_delay = 0;\n"
        "\n"
        "\tdelay2 &= ~(0xff << 24);\n"
        "\tcmd_delay = scan_emmc_cmd_win(mmc, send_status);\n"
        "\tdelay2 |= cmd_delay;\n"
        "\twritel(delay2, host->regs + SD_EMMC_DELAY2);\n"
        "}\n",
        "static u32 set_emmc_cmd_delay(struct mmc_host *mmc, int send_status)\n"
        "{\n"
        "\tstruct meson_host *host = mmc_priv(mmc);\n"
        "\tu32 delay2 = readl(host->regs + SD_EMMC_DELAY2);\n"
        "\tu32 cmd_delay = 0, cmd_size = 0;\n"
        "\n"
        "\tdelay2 &= ~(0xff << 24);\n"
        "\tcmd_delay = scan_emmc_cmd_win(mmc, send_status, &cmd_size);\n"
        "\tdelay2 |= cmd_delay;\n"
        "\twritel(delay2, host->regs + SD_EMMC_DELAY2);\n"
        "\treturn cmd_size;\n"
        "}\n",
        "set_emmc_cmd_delay",
    )
    txt = must_replace(
        txt,
        "static void aml_emmc_hs400_tl1(struct mmc_host *mmc)\n"
        "{\n"
        "\ttl1_emmc_line_timing(mmc);\n"
        "\tset_emmc_cmd_delay(mmc, 1);\n"
        "\temmc_ds_manual_sht(mmc);\n"
        "\tset_emmc_cmd_delay(mmc, 0);\n"
        "}\n",
        "static void aml_emmc_hs400_tl1(struct mmc_host *mmc)\n"
        "{\n"
        "\tu32 cmd_size = 0;\n"
        "\n"
        "\ttl1_emmc_line_timing(mmc);\n"
        "\tcmd_size = set_emmc_cmd_delay(mmc, 1);\n"
        "\temmc_ds_manual_sht(mmc);\n"
        "\tif (cmd_size >= EMMC_CMD_WIN_MAX_SIZE)\n"
        "\t\tset_emmc_cmd_delay(mmc, 0);\n"
        "}\n",
        "aml_emmc_hs400_tl1",
    )
    txt = must_replace(txt, "\temmc_search_cmd_delay(str, repeat_times);", "\temmc_search_cmd_delay(str, repeat_times, NULL);", "scan_emmc_tx_win call")
    txt = must_replace(txt, "\tscan_emmc_cmd_win(host, 0);", "\tscan_emmc_cmd_win(host, 0, NULL);", "mmc_cmd_rx_win_show call")
    print("Patched upstream ohm eMMC HS200/HS400 cmd-window scan fix (f742b7a390)")

if "caps2_quirks" not in txt:
    txt = must_replace(
        txt,
        "static struct mmc_host *sdio_host;\n",
        "static struct mmc_host *sdio_host;\nstatic char *caps2_quirks = \"none\";\n",
        "caps2_quirks decl",
    )
    txt = must_replace(
        txt,
        "\tdevice_property_read_u32(&pdev->dev, \"card_type\",\n\t\t\t\t &host->card_type);\n",
        "\tdevice_property_read_u32(&pdev->dev, \"card_type\",\n\t\t\t\t &host->card_type);\n"
        "\tif (aml_card_type_mmc(host) && caps2_quirks &&\n"
        "\t    !strncmp(caps2_quirks, \"mmc-hs400\", strlen(caps2_quirks))) {\n"
        "\t\tdev_warn(&pdev->dev, \"Force HS400\\n\");\n"
        "\t\tmmc->caps2 |= MMC_CAP2_HS400_1_8V | MMC_CAP2_HS200_1_8V_SDR;\n"
        "\t}\n",
        "caps2_quirks probe",
    )
    txt = must_replace(
        txt,
        "module_platform_driver(meson_mmc_driver);\n",
        "module_platform_driver(meson_mmc_driver);\n\nmodule_param(caps2_quirks, charp, 0444);\nMODULE_PARM_DESC(caps2_quirks, \"Force certain caps2.\");\n",
        "caps2_quirks param",
    )
    print("Patched caps2_quirks (18e6c4626e)")

if "sdio_set_max_reqsz" not in txt:
    anchor = "EXPORT_SYMBOL(sdio_reinit);"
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
    txt = must_replace(txt, anchor, add, "sdio_set_max_reqsz")
    print("Patched sdio_set_max_reqsz")
mmc_c.write_text(txt)

# 3. drivers/amlogic/wifi/wifi_dt.c -> extern_bt_set_enable
wifi_c = ksrc / "drivers/amlogic/wifi/wifi_dt.c"
txt = wifi_c.read_text()
if "extern_bt_set_enable" not in txt:
    anchor = "EXPORT_SYMBOL(extern_wifi_set_enable);"
    add = (
        anchor
        + "\n\nvoid extern_bt_set_enable(int is_on)\n"
        + "{\n"
        + "\tset_usb_bt_power(is_on ? 1 : 0);\n"
        + "\tpr_info(\"BT %s!\\n\", is_on ? \"Enable\" : \"Disable\");\n"
        + "}\n"
        + "EXPORT_SYMBOL(extern_bt_set_enable);\n"
    )
    txt = must_replace(txt, anchor, add, "extern_bt_set_enable")
    wifi_c.write_text(txt)
    print("Patched extern_bt_set_enable")

# 4. drivers/amlogic/memory_ext/aml_cma.c -> export ion_cma_allocated (required by aml_media.ko)
cma_c = ksrc / "drivers/amlogic/memory_ext/aml_cma.c"
txt = cma_c.read_text()
if "EXPORT_SYMBOL(ion_cma_allocated)" not in txt:
    anchor = "static atomic_t cma_allocate;"
    txt = must_replace(
        txt,
        anchor,
        anchor + "\n\nunsigned long ion_cma_allocated;\nEXPORT_SYMBOL(ion_cma_allocated);\n",
        "ion_cma_allocated",
    )
    cma_c.write_text(txt)
    print("Patched EXPORT_SYMBOL(ion_cma_allocated)")

# 5. drivers/amlogic/secmon/secmon.c -> full upstream 2479cd2a7f inout_size_func (0x8200002a) + exports
sec_c = ksrc / "drivers/amlogic/secmon/secmon.c"
txt = sec_c.read_text()
if "inout_size_func" not in txt:
    txt = must_replace(
        txt,
        "static int secmon_dev_registered = DEV_UNREGISTED;",
        "unsigned int sharemem_in_size = IN_SIZE;\n"
        "unsigned int sharemem_out_size = OUT_SIZE;\n"
        "static int secmon_dev_registered = DEV_UNREGISTED;",
        "secmon size vars",
    )
    txt = must_replace(
        txt,
        "#define RESERVE_MEM_SIZE\t0x300000",
        "static void get_sharemem_size(unsigned int function_id)\n"
        "{\n"
        "\tstruct arm_smccc_res res;\n"
        "\n"
        "\tarm_smccc_smc(function_id, 1, 0, 0, 0, 0, 0, 0, &res);\n"
        "\tif (res.a0 != -1)\n"
        "\t\tsharemem_in_size = res.a0;\n"
        "\n"
        "\tarm_smccc_smc(function_id, 2, 0, 0, 0, 0, 0, 0, &res);\n"
        "\tif (res.a0 != -1)\n"
        "\t\tsharemem_out_size = res.a0;\n"
        "}\n\n"
        "#define RESERVE_MEM_SIZE\t0x300000",
        "get_sharemem_size",
    )
    txt = must_replace(
        txt,
        "\tif (!of_property_read_u32(np, \"out_base_func\", &id))\n\t\tphy_out_base = get_sharemem_info(id);\n",
        "\tif (!of_property_read_u32(np, \"out_base_func\", &id))\n\t\tphy_out_base = get_sharemem_info(id);\n\n"
        "\tif (!of_property_read_u32(np, \"inout_size_func\", &id))\n\t\tget_sharemem_size(id);\n",
        "secmon probe inout_size_func",
    )
    txt = must_replace(
        txt,
        "\t\tsharemem_in_base = ioremap_cache(phy_in_base, IN_SIZE);",
        "\t\tsharemem_in_base = ioremap_cache(phy_in_base, sharemem_in_size);",
        "secmon ioremap in",
    )
    txt = must_replace(
        txt,
        "\t\tsharemem_out_base = ioremap_cache(phy_out_base, OUT_SIZE);",
        "\t\tsharemem_out_base = ioremap_cache(phy_out_base, sharemem_out_size);",
        "secmon ioremap out",
    )
    add_sec = (
        "\nunsigned int get_secmon_sharemem_in_size(void)\n{\n\treturn sharemem_in_size;\n}\n"
        "EXPORT_SYMBOL(get_secmon_sharemem_in_size);\n"
        "unsigned int get_secmon_sharemem_out_size(void)\n{\n\treturn sharemem_out_size;\n}\n"
        "EXPORT_SYMBOL(get_secmon_sharemem_out_size);\n"
    )
    txt = txt.rstrip() + "\n" + add_sec
    sec_c.write_text(txt)
    print("Patched full upstream secmon inout_size_func (2479cd2a7f)")

# 6. drivers/amlogic/usb/usb2phy/phy-aml-new-usb2-v2.c -> fix portnum off-by-one
phy_c = ksrc / "drivers/amlogic/usb/usb2phy/phy-aml-new-usb2-v2.c"
txt = phy_c.read_text()
if "if (port > g_phy2_v2->portnum)" in txt:
    txt = txt.replace("if (port > g_phy2_v2->portnum)", "if (port >= g_phy2_v2->portnum)")
    phy_c.write_text(txt)
    print("Patched USB2 PHY portnum bounds check")

# 7. kernel/module.c -> soften check_version CRC rejection on matching 5.4.125 vermagic
mod_c = ksrc / "kernel/module.c"
txt = mod_c.read_text()
old_ret = "return ignore_check_version;"
if "INNOVATEX_SOFT_MODVERSIONS" not in txt:
    txt = must_replace(txt, old_ret, "return 1; /* INNOVATEX_SOFT_MODVERSIONS */", "soft MODVERSIONS")
    mod_c.write_text(txt)
    print("Patched soft MODVERSIONS check_version() in kernel/module.c")
