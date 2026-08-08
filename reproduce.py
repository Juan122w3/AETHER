"""
Reproduce every headline result reported in the README.

Usage:
    python reproduce.py

Runtime is roughly three minutes. Each section prints the numbers quoted
in the README so they can be checked directly against the document.
"""

import numpy as np

from stack_model import (StackConfig, PowerDelivery, VoltageBalance,
                         ElectroThermal)
from optical_model import (OpticalConfig, MODULATORS, link_budget,
                           energy_budget, shoreline_density,
                           evaluate_modulator, minimum_laser_power)
from design_space import (DesignPoint, CONFIGURATIONS, REFERENCE, DATACENTRE,
                          peak_compute, bump_density, cooling_check,
                          speedup, crossover_tiers, WORKLOADS)


def rule(title):
    print("\n" + "=" * 76)
    print(f"  {title}")
    print("=" * 76)


# =============================================================================
# PART ONE -- POWER DELIVERY AND THERMAL
# =============================================================================

def r1_power_delivery():
    rule("1. POWER DELIVERY -- parallel fails on geometry")
    cfg = StackConfig()
    pd = PowerDelivery(cfg)
    print(f"\n  Physical bump ceiling: {pd.max_bump_density():.1f} per mm^2\n")
    print(f"  {'N':>4} {'I [A]':>10} {'bumps/mm2':>11} {'occupancy':>11} "
          f"{'R_pdn [uOhm]':>14}  feasible")
    print("  " + "-" * 68)
    for n in [1, 4, 8, 12, 15]:
        s = pd.summary(n)
        print(f"  {n:>4} {s['stack_current_A']:>10.0f} "
              f"{s['bump_density_per_mm2']:>11.1f} "
              f"{s['occupancy_fraction']*100:>10.1f}% "
              f"{s['pdn_resistance_budget_ohm']*1e6:>14.2f}  "
              f"{'yes' if s['feasible'] else 'NO'}")
    print("\n  Series stacking is required, not an optimisation.")


def r2_leakage_stability():
    rule("2. LEAKAGE-MEDIATED STABILITY")
    cfg = StackConfig()
    vb = VoltageBalance(cfg, shunt=False)
    k = cfg.n_tiers // 2
    print(f"\n  {'alpha_idle':>11} {'v_idle [V]':>12} {'overvoltage':>14}")
    print("  " + "-" * 40)
    for a in [0.8, 0.4, 0.1, 0.0]:
        alpha = np.ones(cfg.n_tiers)
        alpha[k] = a
        v_eq, _ = vb.dc_operating_point(alpha)
        print(f"  {a:>11.2f} {v_eq[k]:>12.4f} "
              f"{(v_eq[k]-cfg.v_nom_V)*1000:>+12.1f} mV")
    print(f"\n  Saturates near +227 mV, below the {cfg.v_breakdown_V:.2f} V")
    print("  breakdown threshold. Failure is wearout, not a destructive event.")


def r3_thermal_sign():
    rule("3. THERMAL FEEDBACK SIGN -- series versus parallel")
    et = ElectroThermal(StackConfig())
    print(f"\n  {'T [K]':>7} {'dP/dT par':>12} {'dP/dT ser':>12} "
          f"{'L par':>9} {'L ser':>9}")
    print("  " + "-" * 54)
    for T in [330, 350, 370, 410]:
        p = et.loop_gain("parallel", T)
        s = et.loop_gain("series", T)
        flag = "  unstable" if p["loop_gain"] > 1 else ""
        print(f"  {T:>7} {p['dP_dT_W_per_K']:>+12.2f} "
              f"{s['dP_dT_W_per_K']:>+12.2f} {p['loop_gain']:>+9.3f} "
              f"{s['loop_gain']:>+9.3f}{flag}")
    print("\n  Sign inverts. Differential mode only: under uniform heating")
    print("  both topologies share the same runaway threshold.")


# =============================================================================
# PART TWO -- OPTICAL INTERFACE
# =============================================================================

def r4_modulator_selection():
    rule("4. MODULATOR SELECTION -- thermal stability decides")
    cfg = OpticalConfig()
    gradient = 15.7
    print(f"\n  Stack gradient: {gradient:.1f} K, no thermal isolation\n")
    print(f"  {'modulator':<26} {'drift':>9} {'tuning':>9} {'area':>10} "
          f"{'pJ/bit':>8}  status")
    print("  " + "-" * 74)
    winner = None
    for m in MODULATORS:
        r = evaluate_modulator(cfg, m, gradient)
        status = ("viable" if r["viable"] else
                  ("unstable" if not r["thermally_stable"] else
                   ("area" if not r["area_ok"] else "margin")))
        if r["viable"] and winner is None:
            winner = m
        print(f"  {m.name:<26} {r['drift_nm']:>7.2f}nm {r['tuning_W']:>7.0f}W "
              f"{r['area_mm2']:>8.0f}mm2 {r['e_bit_pJ']:>7.2f}  {status}")
    print(f"\n  Selected: {winner.name if winner else 'none'}")
    print("  Non-resonant absorption tolerates the gradient with no tuning")
    print("  power and a footprint that fits the photonic area budget.")
    return winner


def r5_laser_optimisation(mod):
    rule("5. LASER POWER OPTIMISATION -- trading unused margin")
    base = OpticalConfig(laser_power_mW=30.0)
    lb = link_budget(base, mod)
    print(f"\n  Baseline 30 mW carries {lb['margin_dB']:+.1f} dB of margin.")
    print(f"  Engineering margin required: "
          f"{base.engineering_margin_dB:.1f} dB\n")
    print(f"  {'P_laser':>9} {'margin':>9} {'laser pJ':>10} {'total pJ':>10} "
          f"{'vs elec':>9}")
    print("  " + "-" * 52)
    for p in [30, 20, 15, 12, 10]:
        c = OpticalConfig(laser_power_mW=float(p))
        l = link_budget(c, mod)
        e = energy_budget(c, mod, 15.7)
        ok = "" if l["closes"] else "  fails"
        print(f"  {p:>7}mW {l['margin_dB']:>+8.1f}dB {e['laser']:>10.2f} "
              f"{e['TOTAL']:>10.2f} {e['vs_electrical']:>8.2f}x{ok}")

    p_min = minimum_laser_power(base, mod)
    c = OpticalConfig(laser_power_mW=p_min)
    e = energy_budget(c, mod, 15.7)
    print(f"\n  Minimum viable: {p_min:.1f} mW -> {e['TOTAL']:.2f} pJ/bit")
    print(f"  Reduction from baseline: {30/p_min:.1f}x laser power")

    print("\n  Laser efficiency sweep at optimised power:")
    print(f"    {'WPE':>6} {'total pJ':>10} {'vs elec':>9}")
    print("    " + "-" * 28)
    for w in [0.15, 0.20, 0.30, 0.40, 0.50]:
        cc = OpticalConfig(laser_power_mW=p_min, laser_wpe=w)
        ee = energy_budget(cc, mod, 15.7)
        tag = "  <- beats electrical" if ee["vs_electrical"] < 1 else ""
        print(f"    {w*100:>5.0f}% {ee['TOTAL']:>10.2f} "
              f"{ee['vs_electrical']:>8.2f}x{tag}")


def r6_shoreline():
    rule("6. SHORELINE DENSITY -- why optics is used at all")
    sd = shoreline_density(OpticalConfig())
    print(f"\n  Waveguides at 20 um pitch : {sd['n_waveguides']:.0f}")
    print(f"  Optical bandwidth         : {sd['optical_TBps']:>8.1f} TB/s")
    print(f"  Electrical bandwidth      : {sd['electrical_TBps']:>8.1f} TB/s")
    print(f"  Ratio                     : {sd['ratio']:>8.0f}x")
    print("\n  Shoreline capacity is not memory bandwidth: filling it would")
    print("  require ~280 HBM4 stacks drawing 8.5 kW. What optics enables")
    print("  is disaggregation -- memory no longer sits beside the die.")


# =============================================================================
# PART THREE -- DESIGN SPACE
# =============================================================================

def r7_tier_sweep():
    rule("7. TIER SWEEP -- the earlier conclusion reverses under optics")
    base = DesignPoint("sweep", 4, 3000.0, 200.0, 1.00, 0.50, 0.55)
    print("\n  3 kW, 200 TB/s optical. Under the electrical interface this")
    print("  sweep was flat; bandwidth no longer binds.\n")
    print(f"  {'N':>4} {'area pk':>10} {'power pk':>10} {'peak':>10} "
          f"{'binds':>8} {'GEMM':>8}")
    print("  " + "-" * 56)
    for n in [1, 2, 4, 6, 8, 10, 12, 16]:
        d = DesignPoint(**{**base.__dict__, "n_tiers": n})
        pc = peak_compute(d)
        print(f"  {n:>4} {pc['by_area']/1e15:>9.2f}P "
              f"{pc['by_power']/1e15:>9.2f}P {pc['peak']/1e15:>9.2f}P "
              f"{pc['binding']:>8} {speedup(d, 2000):>7.1f}x")
    print(f"\n  Area and power limits cross at N = {crossover_tiers(base)}.")


def r8_configurations():
    rule("8. CONFIGURATIONS -- all constraints checked")
    print(f"\n  {'configuration':<18} {'peak':>8} {'binds':>7} {'W/cm2':>8} "
          f"{'bumps':>8} {'GEMM':>8} {'LLM inf':>9}")
    print("  " + "-" * 70)
    for d in CONFIGURATIONS:
        pc, bd, cc = peak_compute(d), bump_density(d), cooling_check(d)
        warn = "" if cc["ok"] else " !"
        print(f"  {d.name:<18} {pc['peak']/1e15:>7.1f}P {pc['binding']:>7} "
              f"{cc['w_cm2']:>7.0f}{warn} {bd['required']:>7.1f} "
              f"{speedup(d, 2000):>7.1f}x {speedup(d, 1.5):>8.0f}x")

    print("\n  Constraint check for the aggressive configuration:")
    d = CONFIGURATIONS[2]
    pc, bd, cc = peak_compute(d), bump_density(d), cooling_check(d)
    rows = [
        ("Compute (area vs power)", pc["by_area"]/1e15, pc["by_power"]/1e15,
         "PFLOPS", pc["binding"] == "area"),
        ("Bump density", bd["required"], bd["ceiling"]*0.5, "per mm2",
         bd["ok"]),
        ("Cooling", cc["w_cm2"], cc["limit"], "W/cm2", cc["ok"]),
    ]
    print(f"\n    {'constraint':<26} {'value':>9} {'limit':>9} {'unit':>9}"
          f"  status")
    print("    " + "-" * 64)
    for name, v, l, u, ok in rows:
        print(f"    {name:<26} {v:>9.1f} {l:>9.1f} {u:>9}  "
              f"{'ok' if ok else 'BINDING'}")


def r9_datacentre():
    rule("9. COMPARISON AGAINST A DATACENTRE ACCELERATOR")
    print(f"\n  Reference part: {DATACENTRE.flops_dense/1e15:.0f} PFLOPS dense,"
          f" {DATACENTRE.bandwidth/1e12:.0f} TB/s, "
          f"{DATACENTRE.power_W:.0f} W\n")
    print(f"  {'configuration':<18} " +
          "".join(f"{w[0].split(',')[0][:10]:>12}" for w in WORKLOADS))
    print("  " + "-" * 68)
    for d in CONFIGURATIONS[1:3]:
        cells = [f"{speedup(d, ai, against=DATACENTRE):>10.1f}x "
                 for _, ai in WORKLOADS]
        print(f"  {d.name:<18} " + "".join(f"{c:>12}" for c in cells))

    d = CONFIGURATIONS[2]
    print(f"\n  The aggressive configuration draws {d.power_W/1000:.0f} kW "
          f"against {DATACENTRE.power_W/1000:.0f} kW.")
    perf_w = (speedup(d, 2000, against=DATACENTRE)
              / (d.power_W / DATACENTRE.power_W))
    print(f"  Performance per watt versus the reference part: {perf_w:.2f}x")
    print("  Absolute throughput is higher; efficiency is not.")


# =============================================================================
if __name__ == "__main__":
    print("=" * 76)
    print("  AETHER -- REPRODUCTION OF ALL REPORTED RESULTS")
    print("=" * 76)

    r1_power_delivery()
    r2_leakage_stability()
    r3_thermal_sign()
    winner = r4_modulator_selection()
    r5_laser_optimisation(winner)
    r6_shoreline()
    r7_tier_sweep()
    r8_configurations()
    r9_datacentre()

    print("\n" + "=" * 76)
    print("  All parameters are declared estimates, not measurements.")
    print("  Results show internal consistency, not validated behaviour.")
    print("=" * 76)
