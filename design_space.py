"""
Design-space exploration for AETHER.

Once the optical interface lifts the bandwidth constraint, tier count
matters again. Under an electrical interface the design sat deep in the
bandwidth-limited regime, so tiers beyond four were idle. That earlier
conclusion reverses here, and this module locates the new crossover.

Constraints tracked simultaneously:
  - peak compute bounded by AREA and by POWER, whichever is lower
  - bump density from the power delivery model
  - cooling limit in W/cm^2
  - achieved performance under the roofline

Reference device: a small desktop accelerator, 500 TFLOPS dense FP4,
273 GB/s. Datacentre comparison: 9 PFLOPS dense FP4, 8 TB/s, 1000 W.

Author: Juan Pablo Bellini, Infinity Industries
License: MIT
"""

from dataclasses import dataclass
import numpy as np

__all__ = ["DesignPoint", "CONFIGURATIONS", "REFERENCE", "DATACENTRE",
           "peak_compute", "bump_density", "achieved", "speedup",
           "crossover_tiers"]


# =============================================================================
@dataclass(frozen=True)
class Device:
    name: str
    flops_dense: float
    bandwidth: float
    power_W: float
    utilization: float
    die_mm2: float


REFERENCE = Device("Desktop accelerator", 500e12, 273e9, 170.0, 0.75, 200.0)
DATACENTRE = Device("Datacentre accelerator", 9e15, 8e12, 1000.0, 0.75, 1600.0)


@dataclass
class DesignPoint:
    """One AETHER configuration."""
    name: str
    n_tiers: int
    power_W: float
    bandwidth_TBps: float
    density_factor: float     # logic density of MoS2 relative to silicon
    freq_factor: float        # achievable clock relative to silicon
    utilization: float

    area_per_tier_mm2: float = 800.0
    v_nom: float = 0.75
    i_per_bump_A: float = 0.20
    bump_pitch_mm: float = 0.150
    cooling_limit_W_cm2: float = 1700.0   # [LIT] two-phase microchannel record
    die_area_cm2: float = 8.0


CONFIGURATIONS = [
    DesignPoint("Conservative",  4,  3000.0,  64.0, 1.00, 0.50, 0.55),
    DesignPoint("Balanced",      8,  5000.0, 200.0, 1.00, 0.60, 0.65),
    DesignPoint("Aggressive",   12,  8000.0, 200.0, 1.30, 0.75, 0.75),
    DesignPoint("Physics ceiling", 16, 13600.0, 565.0, 1.50, 0.85, 0.80),
]


# =============================================================================
def peak_compute(d: DesignPoint, ref: Device = REFERENCE) -> dict:
    """
    Peak FLOPS, bounded independently by area and by power.

    The effective peak is the lower of the two. Which one binds is the
    key design signal: if area binds, more tiers help; if power binds,
    more tiers are wasted silicon.
    """
    area_total = d.area_per_tier_mm2 * d.n_tiers
    by_area = (ref.flops_dense * (area_total / ref.die_mm2)
               * d.density_factor * d.freq_factor)
    by_power = d.power_W * (ref.flops_dense / ref.power_W)
    return {
        "by_area": by_area, "by_power": by_power,
        "peak": min(by_area, by_power),
        "binding": "area" if by_area < by_power else "power",
    }


def bump_density(d: DesignPoint) -> dict:
    """Power bumps per mm^2 required, versus the physical ceiling."""
    i_stack = d.power_W / (d.n_tiers * d.v_nom)
    required = (2 * i_stack / d.i_per_bump_A) / d.area_per_tier_mm2
    ceiling = 1.0 / d.bump_pitch_mm ** 2
    return {
        "stack_current_A": i_stack,
        "required": required, "ceiling": ceiling,
        "occupancy": required / ceiling,
        "ok": required < ceiling * 0.5,     # half, leaving room for signal
    }


def cooling_check(d: DesignPoint) -> dict:
    w_cm2 = d.power_W / d.die_area_cm2
    return {
        "w_cm2": w_cm2, "limit": d.cooling_limit_W_cm2,
        "headroom": d.cooling_limit_W_cm2 / w_cm2,
        "ok": w_cm2 < d.cooling_limit_W_cm2,
    }


def achieved(d: DesignPoint, arithmetic_intensity: float,
             ref: Device = REFERENCE) -> float:
    """Roofline: min(compute, bandwidth * arithmetic intensity)."""
    pk = peak_compute(d, ref)["peak"]
    return min(pk * d.utilization,
               d.bandwidth_TBps * 1e12 * arithmetic_intensity)


def speedup(d: DesignPoint, arithmetic_intensity: float,
            against: Device = REFERENCE, ref: Device = REFERENCE) -> float:
    ours = achieved(d, arithmetic_intensity, ref)
    theirs = min(against.flops_dense * against.utilization,
                 against.bandwidth * arithmetic_intensity)
    return ours / theirs


def crossover_tiers(d: DesignPoint, max_n: int = 40) -> int:
    """
    Tier count at which the power limit overtakes the area limit.

    Below this, each additional tier adds compute. Above it, the power
    budget is exhausted and further tiers contribute nothing.
    """
    for n in range(1, max_n + 1):
        trial = DesignPoint(**{**d.__dict__, "n_tiers": n})
        pc = peak_compute(trial)
        if pc["by_area"] >= pc["by_power"]:
            return n
    return max_n


WORKLOADS = [
    ("LLM inference, batch 1", 1.5),
    ("LLM inference, batch 32", 45.0),
    ("LLM training", 400.0),
    ("Dense GEMM", 2000.0),
]
