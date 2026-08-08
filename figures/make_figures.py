"""
Generate all figures for the AETHER study.

Every figure is a MODEL OUTPUT, not a measurement. Each carries a footer
stating so, because a plot that looks like data invites being read as data.

Usage:
    python make_figures.py

Writes to figures/ with descriptive filenames.
"""

import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from stack_model import (StackConfig, PowerDelivery, VoltageBalance,
                         ElectroThermal)
from optical_model import (OpticalConfig, MODULATORS, link_budget,
                           energy_budget, shoreline_density,
                           evaluate_modulator)
from design_space import (DesignPoint, CONFIGURATIONS, DATACENTRE,
                          peak_compute, cooling_check, speedup,
                          crossover_tiers, WORKLOADS)

plt.rcParams.update({
    "figure.dpi": 150, "font.size": 9, "axes.grid": True,
    "grid.alpha": 0.22, "axes.spines.top": False, "axes.spines.right": False,
    "figure.facecolor": "white",
})

BLUE, RED, GREEN, AMBER, GREY = "#2563eb", "#dc2626", "#059669", "#d97706", "#6b7280"
OUT = "figures"
DISCLAIMER = ("Model output, not measurement. All input parameters are "
              "declared estimates.")


def finish(fig, name):
    fig.text(0.5, 0.005, DISCLAIMER, ha="center", fontsize=6.5,
             color=GREY, style="italic")
    fig.tight_layout(rect=[0, 0.028, 1, 1])
    path = os.path.join(OUT, name)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    print(f"  wrote {path}")


# =============================================================================
def fig_bump_feasibility():
    cfg = StackConfig()
    pd = PowerDelivery(cfg)
    fig, ax = plt.subplots(figsize=(6.2, 3.7))

    n = np.arange(1, 25)
    dens = np.array([pd.bump_density(int(k)) for k in n])
    ceiling = pd.max_bump_density()

    ax.semilogy(n, dens, "o-", color=BLUE, lw=2, ms=4,
                label="Required power bumps")
    ax.axhline(ceiling, color=RED, ls="--", lw=1.8,
               label=f"Physical ceiling ({ceiling:.0f}/mm$^2$, 150 µm pitch)")
    ax.axhline(ceiling * 0.5, color=AMBER, ls=":", lw=1.5,
               label="50 % (leaves room for signal)")
    ax.fill_between(n, ceiling, 1e4, color=RED, alpha=0.06)
    ax.annotate("parallel:\n394 % of ceiling", xy=(1, dens[0]),
                xytext=(3.5, 300), fontsize=7.5, color=RED,
                arrowprops=dict(arrowstyle="->", color=RED, lw=1))
    ax.set_xlabel("Series-connected tiers (N)")
    ax.set_ylabel("Power bump density [1/mm$^2$]")
    ax.set_title("Parallel power delivery fails on geometry alone")
    ax.set_xlim(1, 24); ax.set_ylim(1, 1e3)
    ax.legend(fontsize=7.5, loc="upper right")
    finish(fig, "01_bump_feasibility.png")


def fig_leakage_equilibrium():
    cfg = StackConfig()
    vb = VoltageBalance(cfg, shunt=False)
    k = cfg.n_tiers // 2

    alphas = np.linspace(0, 1, 30)
    v_idle, v_others = [], []
    for a in alphas:
        al = np.ones(cfg.n_tiers); al[k] = a
        v_eq, _ = vb.dc_operating_point(al)
        v_idle.append(v_eq[k]); v_others.append(v_eq[0])

    fig, ax = plt.subplots(figsize=(6.2, 3.7))
    ax.plot(alphas, v_idle, color=RED, lw=2.2, label="Idle tier")
    ax.plot(alphas, v_others, color=BLUE, lw=2.2, label="Active tiers")
    ax.axhline(cfg.v_breakdown_V, color="k", ls="--", lw=1.6,
               label="Gate-oxide breakdown")
    ax.axhspan(cfg.v_nom_V - cfg.v_window_V, cfg.v_nom_V + cfg.v_window_V,
               color=GREEN, alpha=0.15, label="Timing window")
    ax.annotate(f"saturates at +227 mV\n({v_idle[0]:.3f} V)",
                xy=(0, v_idle[0]), xytext=(0.18, 1.03), fontsize=7.5,
                arrowprops=dict(arrowstyle="->", lw=1))
    ax.set_xlabel("Activity factor of the idle tier")
    ax.set_ylabel("Equilibrium tier voltage [V]")
    ax.set_title("Exponential leakage bounds the overvoltage below breakdown")
    ax.legend(fontsize=7.5, loc="center right")
    finish(fig, "02_leakage_equilibrium.png")


def fig_thermal_sign():
    et = ElectroThermal(StackConfig())
    T = np.arange(325, 425, 5)
    par = [et.loop_gain("parallel", float(t)) for t in T]
    ser = [et.loop_gain("series", float(t)) for t in T]

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.6, 3.7))

    a1.plot(T, [p["dP_dT_W_per_K"] for p in par], color=RED, lw=2.2,
            label="Parallel (shared V)")
    a1.plot(T, [s["dP_dT_W_per_K"] for s in ser], color=GREEN, lw=2.2,
            label="Series (shared I)")
    a1.axhline(0, color="k", lw=1)
    a1.set_yscale("symlog", linthresh=1)
    a1.set_xlabel("Operating temperature [K]")
    a1.set_ylabel("dP/dT of a perturbed tier [W/K]")
    a1.set_title("Sign of the differential thermal response")
    a1.legend(fontsize=7.5)

    a2.plot(T, [p["loop_gain"] for p in par], color=RED, lw=2.2,
            label="Parallel")
    a2.plot(T, [s["loop_gain"] for s in ser], color=GREEN, lw=2.2,
            label="Series")
    a2.axhline(1.0, color="k", ls="--", lw=1.6, label="L = 1 (instability)")
    a2.axhline(0, color=GREY, lw=0.9)
    a2.set_yscale("symlog", linthresh=1)
    a2.set_xlabel("Operating temperature [K]")
    a2.set_ylabel("Loop gain  L = (dP/dT)·R$_{th}$")
    a2.set_title("Parallel crosses L = 1; series never does")
    a2.legend(fontsize=7.5)

    fig.suptitle("Series stacking inverts differential thermal feedback",
                 fontsize=10.5)
    finish(fig, "03_thermal_feedback_sign.png")


def fig_modulator_selection():
    cfg = OpticalConfig()
    grad = 15.7
    res = [(m, evaluate_modulator(cfg, m, grad)) for m in MODULATORS]

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10.4, 3.9))
    names = [m.name.replace(" ", "\n", 1) for m, _ in res]
    y = np.arange(len(res))

    drift = [r["drift_nm"] for _, r in res]
    tol = [m.tolerance_nm for m, _ in res]
    colors = [GREEN if r["thermally_stable"] else RED for _, r in res]
    a1.barh(y, drift, color=colors, alpha=0.8, height=0.55, label="Drift")
    a1.scatter(tol, y, marker="|", s=220, color="k", lw=2, zorder=3,
               label="Tolerance")
    a1.set_yticks(y); a1.set_yticklabels(names, fontsize=7)
    a1.set_xlabel("Spectral shift at 15.7 K gradient [nm]")
    a1.set_title("Thermal stability decides")
    a1.legend(fontsize=7.5); a1.invert_yaxis()

    area = [r["area_mm2"] for _, r in res]
    a2.barh(y, area, color=[GREEN if r["area_ok"] else RED for _, r in res],
            alpha=0.8, height=0.55)
    a2.axvline(cfg.photonic_area_budget_mm2, color="k", ls="--", lw=1.6,
               label=f"Area budget ({cfg.photonic_area_budget_mm2:.0f} mm$^2$)")
    a2.set_xscale("log")
    a2.set_yticks(y); a2.set_yticklabels([])
    a2.set_xlabel("Modulator array footprint [mm$^2$]")
    a2.set_title("Mach-Zehnder is stable but does not fit")
    a2.legend(fontsize=7.5); a2.invert_yaxis()

    fig.suptitle("Modulator selection: graphene electro-absorption is the "
                 "only viable option", fontsize=10.5)
    finish(fig, "04_modulator_selection.png")


def fig_laser_optimisation():
    mod = MODULATORS[5]     # graphene EAM
    powers = np.arange(30, 8, -0.5)
    margins, totals = [], []
    for p in powers:
        c = OpticalConfig(laser_power_mW=float(p))
        margins.append(link_budget(c, mod)["margin_dB"])
        totals.append(energy_budget(c, mod, 15.7)["TOTAL"])

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10.2, 3.8))

    a1.plot(powers, margins, color=BLUE, lw=2.2)
    a1.axhline(3.0, color=RED, ls="--", lw=1.6, label="Required margin (3 dB)")
    a1.axvline(15, color=GREEN, ls=":", lw=1.8, label="Selected (15 mW)")
    a1.axvline(30, color=GREY, ls=":", lw=1.5, label="Original (30 mW)")
    a1.set_xlabel("Launch power [mW]")
    a1.set_ylabel("Link margin [dB]")
    a1.set_title("The baseline carried 6.9 dB of unused margin")
    a1.legend(fontsize=7.5)

    a2.plot(powers, totals, color=BLUE, lw=2.2, label="Total energy")
    a2.axhline(2.0, color=RED, ls="--", lw=1.6, label="Electrical baseline")
    a2.axvline(15, color=GREEN, ls=":", lw=1.8)
    a2.annotate("4.98 pJ/bit", xy=(30, 4.98), xytext=(24, 5.4), fontsize=7.5)
    a2.annotate("2.98 pJ/bit", xy=(15, 2.98), xytext=(16.5, 3.6), fontsize=7.5,
                color=GREEN)
    a2.set_xlabel("Launch power [mW]")
    a2.set_ylabel("Energy per bit [pJ]")
    a2.set_title("Halving launch power cuts energy 40 %")
    a2.legend(fontsize=7.5)

    fig.suptitle("Laser power optimisation", fontsize=10.5)
    finish(fig, "05_laser_optimisation.png")


def fig_energy_breakdown():
    mod = MODULATORS[5]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10.2, 3.8))

    e = energy_budget(OpticalConfig(laser_power_mW=15.0), mod, 15.7)
    keys = [k for k in e if k not in ("TOTAL", "vs_electrical")]
    vals = [e[k] for k in keys]
    cols = [RED if k == "laser" else BLUE for k in keys]
    a1.barh(np.arange(len(keys)), vals, color=cols, alpha=0.82, height=0.6)
    a1.set_yticks(np.arange(len(keys)))
    a1.set_yticklabels(keys, fontsize=8)
    a1.set_xlabel("Energy per bit [pJ]")
    a1.set_title(f"Laser is {100*e['laser']/e['TOTAL']:.0f} % of the budget")
    a1.invert_yaxis()

    wpe = np.linspace(0.10, 0.60, 40)
    tot = [energy_budget(OpticalConfig(laser_power_mW=15.0, laser_wpe=float(w)),
                         mod, 15.7)["TOTAL"] for w in wpe]
    a2.plot(wpe * 100, tot, color=BLUE, lw=2.2)
    a2.axhline(2.0, color=RED, ls="--", lw=1.6, label="Electrical baseline")
    idx = int(np.argmin(np.abs(np.array(tot) - 2.0)))
    a2.axvline(wpe[idx] * 100, color=GREEN, ls=":", lw=1.8,
               label=f"Break-even ≈ {wpe[idx]*100:.0f} %")
    a2.axvspan(10, 20, color=GREY, alpha=0.12)
    a2.text(12, max(tot) * 0.9, "commercial\nrange", fontsize=7, color=GREY)
    a2.set_xlabel("Laser wall-plug efficiency [%]")
    a2.set_ylabel("Energy per bit [pJ]")
    a2.set_title("Break-even sits near 30 % efficiency")
    a2.legend(fontsize=7.5)

    fig.suptitle("Optical link energy budget", fontsize=10.5)
    finish(fig, "06_energy_budget.png")


def fig_shoreline():
    sd = shoreline_density(OpticalConfig())
    fig, ax = plt.subplots(figsize=(6.0, 3.7))
    bars = ax.bar(["Electrical\n(18 pins/mm, 8 Gb/s)",
                   "Optical\n(5650 waveguides, 16λ)"],
                  [sd["electrical_TBps"], sd["optical_TBps"]],
                  color=[RED, GREEN], alpha=0.82, width=0.55)
    ax.set_yscale("log")
    ax.set_ylabel("Bandwidth per die perimeter [TB/s]")
    ax.set_title(f"Optics raises shoreline density {sd['ratio']:.0f}×")
    for b, v in zip(bars, [sd["electrical_TBps"], sd["optical_TBps"]]):
        ax.text(b.get_x() + b.get_width()/2, v * 1.25, f"{v:.1f} TB/s",
                ha="center", fontsize=8.5, fontweight="bold")
    ax.text(0.5, 0.06,
            "Capacity, not memory bandwidth: filling it needs ~280 HBM4 stacks",
            transform=ax.transAxes, ha="center", fontsize=7, color=GREY,
            style="italic")
    finish(fig, "07_shoreline_density.png")


def fig_tier_sweep():
    base = DesignPoint("sweep", 4, 3000.0, 200.0, 1.00, 0.50, 0.55)
    n = np.arange(1, 21)
    by_area, by_power, gemm = [], [], []
    for k in n:
        d = DesignPoint(**{**base.__dict__, "n_tiers": int(k)})
        pc = peak_compute(d)
        by_area.append(pc["by_area"] / 1e15)
        by_power.append(pc["by_power"] / 1e15)
        gemm.append(speedup(d, 2000))
    cross = crossover_tiers(base)

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10.2, 3.8))

    a1.plot(n, by_area, color=BLUE, lw=2.2, label="Area limit")
    a1.plot(n, by_power, color=RED, lw=2.2, label="Power limit (3 kW)")
    a1.plot(n, np.minimum(by_area, by_power), color="k", lw=3, alpha=0.35,
            label="Effective peak")
    a1.axvline(cross, color=GREEN, ls=":", lw=1.8,
               label=f"Crossover (N = {cross})")
    a1.set_xlabel("Series-connected tiers")
    a1.set_ylabel("Peak compute [PFLOPS]")
    a1.set_title("Area binds below N = 9, power above")
    a1.legend(fontsize=7.5)

    a2.plot(n, gemm, "o-", color=BLUE, lw=2, ms=4, label="With optics")
    a2.axhline(gemm[3], color=GREY, ls="--", lw=1.5,
               label="Flat under electrical interface")
    a2.axvline(cross, color=GREEN, ls=":", lw=1.8)
    a2.set_xlabel("Series-connected tiers")
    a2.set_ylabel("Speedup versus desktop reference (GEMM)")
    a2.set_title("The earlier flat result reverses")
    a2.legend(fontsize=7.5)

    fig.suptitle("Tier count matters once bandwidth stops binding",
                 fontsize=10.5)
    finish(fig, "08_tier_sweep.png")


def fig_configurations():
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10.6, 3.9))
    names = [d.name for d in CONFIGURATIONS]
    x = np.arange(len(names))

    gemm = [speedup(d, 2000) for d in CONFIGURATIONS]
    infer = [speedup(d, 1.5) for d in CONFIGURATIONS]
    w = 0.36
    a1.bar(x - w/2, gemm, w, color=BLUE, alpha=0.85, label="Dense GEMM")
    a1.bar(x + w/2, infer, w, color=GREEN, alpha=0.85, label="LLM inference")
    a1.set_yscale("log")
    a1.set_xticks(x); a1.set_xticklabels(names, fontsize=7.5, rotation=12)
    a1.set_ylabel("Speedup versus desktop reference")
    a1.set_title("Performance by configuration")
    a1.legend(fontsize=7.5)

    wcm2 = [cooling_check(d)["w_cm2"] for d in CONFIGURATIONS]
    cols = [GREEN if cooling_check(d)["ok"] else RED for d in CONFIGURATIONS]
    a2.bar(x, wcm2, 0.5, color=cols, alpha=0.85)
    a2.axhline(1700, color="k", ls="--", lw=1.8,
               label="Two-phase microchannel record")
    a2.set_xticks(x); a2.set_xticklabels(names, fontsize=7.5, rotation=12)
    a2.set_ylabel("Power density [W/cm$^2$]")
    a2.set_title("Cooling headroom")
    a2.legend(fontsize=7.5)

    fig.suptitle("Design configurations and their thermal cost", fontsize=10.5)
    finish(fig, "09_configurations.png")


def fig_vs_datacentre():
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    ais = [w[1] for w in WORKLOADS]
    labels = [w[0] for w in WORKLOADS]
    x = np.arange(len(ais))
    w = 0.36

    for i, (d, col) in enumerate(zip(CONFIGURATIONS[1:3], [BLUE, GREEN])):
        vals = [speedup(d, ai, against=DATACENTRE) for ai in ais]
        ax.bar(x + (i - 0.5) * w, vals, w, color=col, alpha=0.85,
               label=f"{d.name} ({d.power_W/1000:.0f} kW)")
    ax.axhline(1.0, color="k", ls="--", lw=1.6, label="Parity")
    ax.set_yscale("log")
    ax.set_xticks(x)
    ax.set_xticklabels([l.replace(", ", "\n") for l in labels], fontsize=7.5)
    ax.set_ylabel("Speedup versus datacentre accelerator")
    ax.set_title("Advantage comes from bandwidth, not compute")
    ax.legend(fontsize=7.5)
    ax.text(0.5, 0.03, "Performance per watt is 0.33× the reference part",
            transform=ax.transAxes, ha="center", fontsize=7.5, color=RED,
            style="italic")
    finish(fig, "10_vs_datacentre.png")


# =============================================================================
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print("Generating figures...\n")
    fig_bump_feasibility()
    fig_leakage_equilibrium()
    fig_thermal_sign()
    fig_modulator_selection()
    fig_laser_optimisation()
    fig_energy_breakdown()
    fig_shoreline()
    fig_tier_sweep()
    fig_configurations()
    fig_vs_datacentre()
    print("\nDone.")
