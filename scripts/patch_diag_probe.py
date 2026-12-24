#!/usr/bin/env python3
"""Inject zero-KMI black-box boot telemetry for pure-diag variant ONLY:
  1. Skip scrambler_ramoops_init() in fs/pstore/ram.c so ramoops@0x07400000 is 100% plaintext ASCII.
  2. Add drivers/misc/innovatex_diag.c:
     - early_initcall: maps 0x074ff000 (ioremap_wc), writes stage breadcrumbs, and arms S905X4 SC2
       hardware watchdog (0xfe002100) for 20 seconds so even a hard deadlock forces warm SoC reset.
     - core/arch/subsys/fs/device/late_initcall: logs each stage to 0x074ff000 + pr_emerg().
     - late_initcall: schedules a 25s delayed_work that triggers a 50ms SC2 HW WDT warm reset even
       if vendor_boot_a meson_gxbb_wdt.ko took over feeding, guaranteeing full plaintext ramoops dump.
"""
import pathlib
import sys

ksrc = pathlib.Path(sys.argv[1])

# 1. Disable ramoops scrambler call (zero Kconfig/KMI impact!)
ram_c = ksrc / "fs/pstore/ram.c"
txt = ram_c.read_text()
anchor = "scrambler_ramoops_init();"
assert anchor in txt, "scrambler_ramoops_init() not found in fs/pstore/ram.c"
txt = txt.replace(anchor, "/* INNOVATEX_DIAG: keep ramoops plaintext */ (void)0;", 1)
ram_c.write_text(txt)
print("Patched fs/pstore/ram.c to keep ramoops@0x07400000 plaintext")

# 2. Add drivers/misc/innovatex_diag.c
diag_c = ksrc / "drivers/misc/innovatex_diag.c"
diag_c.write_text(r'''// SPDX-License-Identifier: GPL-2.0
#include <linux/bitops.h>
#include <linux/init.h>
#include <linux/io.h>
#include <linux/jiffies.h>
#include <linux/kernel.h>
#include <linux/string.h>
#include <linux/workqueue.h>
#include <asm/barrier.h>

#define SC2_WDT_PHYS		0xfe002100UL
#define DIAG_RAMOOPS_TAIL_PHYS	0x074ff000UL
#define DIAG_BUF_SIZE		0x1000U

static void __iomem *diag_buf;
static u32 diag_pos;

static void diag_log(const char *msg)
{
	size_t i, len;

	if (!diag_buf)
		diag_buf = ioremap_wc(DIAG_RAMOOPS_TAIL_PHYS, DIAG_BUF_SIZE);
	if (!diag_buf)
		return;

	len = strlen(msg);
	for (i = 0; i < len && diag_pos < (DIAG_BUF_SIZE - 1); i++)
		writeb((u8)msg[i], diag_buf + diag_pos++);
	writeb(0, diag_buf + diag_pos);
	dsb(sy);
}

static void sc2_arm_wdt(u32 ms)
{
	void __iomem *wdt = ioremap(SC2_WDT_PHYS, 0x10);
	u32 ctrl1, rst_bit, ctrl;

	if (!wdt)
		return;
	ctrl1 = readl(wdt + 0x4);
	rst_bit = !(ctrl1 & BIT(17)) ? BIT(22) : 0;
	ctrl = (24000U & 0x3ffffU) | rst_bit | BIT(24) | BIT(25);
	writel(ctrl, wdt + 0x0);
	writel(0, wdt + 0xc);
	writel(ms & 0xffffU, wdt + 0x8);
	writel(ctrl | BIT(18), wdt + 0x0);
	writel(0, wdt + 0xc);
	dsb(sy);
	iounmap(wdt);
}

static void innovatex_diag_reboot_fn(struct work_struct *work)
{
	pr_emerg("INNOVATEX_DIAG: 25s watchdog trigger -> warm SC2 WDT reset!\n");
	diag_log("STAGE:TIMEOUT_25S_WDT_RESET\n");
	sc2_arm_wdt(50);
}

static DECLARE_DELAYED_WORK(diag_reboot_work, innovatex_diag_reboot_fn);

static int __init innovatex_diag_early(void)
{
	u32 i;

	diag_buf = ioremap_wc(DIAG_RAMOOPS_TAIL_PHYS, DIAG_BUF_SIZE);
	if (diag_buf) {
		for (i = 0; i < 256; i++)
			writeb(0, diag_buf + i);
		diag_pos = 0;
	}
	diag_log("=== INNOVATEX_DIAG_V1 ===\nSTAGE:EARLY_INIT\n");
	sc2_arm_wdt(20000);
	pr_emerg("INNOVATEX_DIAG: EARLY_INIT (SC2 HW WDT armed 20s)\n");
	return 0;
}
early_initcall(innovatex_diag_early);

static int __init innovatex_diag_core(void)
{
	diag_log("STAGE:CORE_INIT\n");
	pr_emerg("INNOVATEX_DIAG: CORE_INIT\n");
	return 0;
}
core_initcall(innovatex_diag_core);

static int __init innovatex_diag_arch(void)
{
	diag_log("STAGE:ARCH_INIT\n");
	pr_emerg("INNOVATEX_DIAG: ARCH_INIT\n");
	return 0;
}
arch_initcall(innovatex_diag_arch);

static int __init innovatex_diag_subsys(void)
{
	diag_log("STAGE:SUBSYS_INIT\n");
	pr_emerg("INNOVATEX_DIAG: SUBSYS_INIT\n");
	return 0;
}
subsys_initcall(innovatex_diag_subsys);

static int __init innovatex_diag_fs(void)
{
	diag_log("STAGE:FS_INIT\n");
	pr_emerg("INNOVATEX_DIAG: FS_INIT\n");
	return 0;
}
fs_initcall(innovatex_diag_fs);

static int __init innovatex_diag_device(void)
{
	diag_log("STAGE:DEVICE_INIT\n");
	pr_emerg("INNOVATEX_DIAG: DEVICE_INIT\n");
	return 0;
}
device_initcall(innovatex_diag_device);

static int __init innovatex_diag_late(void)
{
	diag_log("STAGE:LATE_INIT\n");
	pr_emerg("INNOVATEX_DIAG: LATE_INIT (scheduling 25s warm WDT capture)\n");
	schedule_delayed_work(&diag_reboot_work, msecs_to_jiffies(25000));
	return 0;
}
late_initcall(innovatex_diag_late);
''')

misc_mk = ksrc / "drivers/misc/Makefile"
mk_txt = misc_mk.read_text()
if "innovatex_diag.o" not in mk_txt:
    misc_mk.write_text(mk_txt.rstrip() + "\nobj-y += innovatex_diag.o\n")
print("Injected drivers/misc/innovatex_diag.c")
