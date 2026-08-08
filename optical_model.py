"""
Co-packaged optical memory interface for series-stacked logic.

The electrical memory interface is bounded by die-edge shoreline: each pin
carries one bit stream, and pins are limited by microbump pitch along the
perimeter. Optics lifts that bound because one waveguide carries many
wavelengths simultaneously.

Four constraints are modelled and the binding one identified:

  1. LinkBudget      -- launch power minus losses versus detector need
  2. EnergyBudget    -- laser + modulator + receiver + thermal tuning
  3. ShorelineDensity-- Gb/s per mm of die edge, optical versus electrical
  4. ThermalStability-- spectral drift of the modulator with temperature

Constraint 4 is the one that decides the architecture. Resonant modulators
drift roughly 80 pm/K; with a 0.8 nm channel grid this allows about 1 K of
gradient. A stack dissipating kilowatts cannot hold 1 K, so non-resonant
modulators are required.

All parameters are declared estimates. Provenance is annotated as [LIT]
published, [EST] reasoned estimate, [SPEC] design choice.

Author: Juan Pablo Bellini, Infinity Industries
License: MIT
"""

from dataclasses import dataclass
import numpy as np

__all__ = ["OpticalConfig", "Modulator", "MODULATORS",
           "link_budget", "energy_budget", "shoreline_density",
           "thermal_stability", "evaluate_modulator"]


# =============================================================================
@dataclass
class Modulator:
    """A modulator technology option."""
    name: str
    kind: str                      # resonant | interferometric | absorptive
    drift_pm_K: float              # spectral drift with temperature  [LIT]
    tolerance_nm: float            # spectral width the channel tolerates
    insertion_loss_dB: float       # [LIT]
    drive_energy_pJ: float         # [LIT]
    footprint_um2: float           # [LIT]
    tuning_mW_per_K: float         # heater power to correct 1 K  [EST]
    max_rate_Gbps: float           # [LIT]


MODULATORS = [
    Modulator("Silicon microring",     "resonant",        80.0, 0.08,
              2.5, 0.050,    400.0, 0.40,  60.0),
    Modulator("Graphene-on-ring",      "resonant",        80.0, 0.10,
              2.0, 0.020,    300.0, 0.40, 100.0),
    Modulator("Mach-Zehnder (Si)",     "interferometric",  0.9, 4.00,
              4.5, 0.450, 200000.0, 0.05,  50.0),
    Modulator("Graphene Mach-Zehnder", "interferometric",  0.9, 4.00,
              3.5, 0.080,  40000.0, 0.05,  80.0),
    Modulator("Ge electro-absorption", "absorptive",     400.0, 2.00,
              4.0, 0.030,     50.0, 0.10,  60.0),
    Modulator("Graphene EAM",          "absorptive",     150.0, 3.00,
              3.5, 0.015,    100.0, 0.10, 100.0),
]


@dataclass
class OpticalConfig:
    # --- Laser -------------------------------------------------------
    laser_power_mW: float = 15.0     # [SPEC] optimised, see note below
    laser_wpe: float = 0.15          # [LIT] wall-plug efficiency 10-20 %

    # --- Fixed optical losses (dB) -----------------------------------
    coupling_loss_dB: float = 2.0    # [LIT] grating coupler, each end
    waveguide_loss_dB_cm: float = 1.5  # [LIT] silicon strip waveguide
    waveguide_length_cm: float = 2.0   # [SPEC]
    mux_loss_dB: float = 1.5         # [LIT]
    demux_loss_dB: float = 1.5       # [LIT]
    through_loss_per_ring_dB: float = 0.05   # [EST]
    extinction_ratio_dB: float = 6.0 # [LIT] modulation depth penalty

    # --- WDM ---------------------------------------------------------
    n_wavelengths: int = 16          # [SPEC]
    rate_per_channel_Gbps: float = 50.0   # [LIT]
    channel_spacing_nm: float = 0.8  # [SPEC] 100 GHz grid

    # --- Receiver ----------------------------------------------------
    responsivity_A_W: float = 0.35   # [LIT] waveguide-integrated graphene
    required_photocurrent_uA: float = 20.0  # [EST] BER 1e-12 at 50 Gb/s
    engineering_margin_dB: float = 3.0

    # --- Electrical energy terms (pJ/bit) ----------------------------
    driver_pJ: float = 0.30          # [EST]
    tia_pJ: float = 0.40             # [EST]
    serdes_pJ: float = 0.25          # [EST]

    # --- Geometry ----------------------------------------------------
    waveguide_pitch_um: float = 20.0 # [EST] including bend radius
    shoreline_mm: float = 113.0      # [SPEC] perimeter of an 800 mm^2 die
    photonic_area_budget_mm2: float = 60.0   # [SPEC]

    # --- Electrical baseline for comparison --------------------------
    elec_pins_per_mm: float = 18.0   # [EST] microbump density
    elec_gbps_per_pin: float = 8.0   # [LIT] HBM4 per-pin rate
    elec_pJ_per_bit: float = 2.00    # [LIT] full electrical interface

    def fixed_loss_dB(self):
        return (self.coupling_loss_dB * 2
                + self.waveguide_loss_dB_cm * self.waveguide_length_cm
                + self.mux_loss_dB + self.demux_loss_dB
                + self.through_loss_per_ring_dB * self.n_wavelengths
                + self.extinction_ratio_dB)

    def n_waveguides(self):
        return self.shoreline_mm * 1000 / self.waveguide_pitch_um


# =============================================================================
def link_budget(cfg: OpticalConfig, mod: Modulator) -> dict:
    """Optical power reaching the detector versus what it needs."""
    launch_dBm = 10 * np.log10(cfg.laser_power_mW)
    total_loss = cfg.fixed_loss_dB() + mod.insertion_loss_dB
    received_dBm = launch_dBm - total_loss
    photocurrent_uA = ((10 ** (received_dBm / 10)) * 1e-3
                       * cfg.responsivity_A_W * 1e6)
    margin_dB = 10 * np.log10(photocurrent_uA / cfg.required_photocurrent_uA)
    return {
        "launch_dBm": launch_dBm, "total_loss_dB": total_loss,
        "received_dBm": received_dBm, "photocurrent_uA": photocurrent_uA,
        "margin_dB": margin_dB,
        "closes": margin_dB > cfg.engineering_margin_dB,
    }


def energy_budget(cfg: OpticalConfig, mod: Modulator,
                  gradient_K: float = 0.0, closed_loop: bool = False) -> dict:
    """
    Energy per bit, broken down by contributor.

    The laser dominates because wall-plug efficiency is low: every
    milliwatt of light costs roughly seven of electricity at 15 %.
    Reducing launch power to the minimum that still closes the link is
    therefore the single largest optimisation available.
    """
    rate_per_lambda = cfg.rate_per_channel_Gbps * 1e9
    laser_pJ = (cfg.laser_power_mW * 1e-3 / cfg.laser_wpe
                / rate_per_lambda * 1e12)

    drift_nm = gradient_K * mod.drift_pm_K / 1000
    if drift_nm <= mod.tolerance_nm:
        correction_K = 0.0
    else:
        correction_K = gradient_K * (0.2 if closed_loop else 1.0)
    n_tuned = 2 if mod.kind == "resonant" else 1
    tuning_pJ = (mod.tuning_mW_per_K * correction_K * 1e-3 * n_tuned
                 / rate_per_lambda * 1e12)

    terms = {
        "laser": laser_pJ,
        "thermal tuning": tuning_pJ,
        "modulator drive": mod.drive_energy_pJ,
        "driver": cfg.driver_pJ,
        "TIA": cfg.tia_pJ,
        "serdes": cfg.serdes_pJ,
    }
    terms["TOTAL"] = sum(terms.values())
    terms["vs_electrical"] = terms["TOTAL"] / cfg.elec_pJ_per_bit
    return terms


def shoreline_density(cfg: OpticalConfig) -> dict:
    """Bandwidth per mm of die edge. This is where optics wins."""
    n_wg = cfg.n_waveguides()
    optical_Gbps = n_wg * cfg.n_wavelengths * cfg.rate_per_channel_Gbps
    electrical_Gbps = (cfg.shoreline_mm * cfg.elec_pins_per_mm
                       * cfg.elec_gbps_per_pin)
    return {
        "n_waveguides": n_wg,
        "optical_TBps": optical_Gbps / 8 / 1000,
        "electrical_TBps": electrical_Gbps / 8 / 1000,
        "ratio": optical_Gbps / electrical_Gbps,
    }


def thermal_stability(cfg: OpticalConfig, mod: Modulator,
                      gradient_K: float) -> dict:
    """
    Spectral drift versus what the WDM grid tolerates.

    Ten per cent of channel spacing is taken as the tolerable drift for
    resonant devices, beyond which adjacent-channel crosstalk degrades
    the bit error rate.
    """
    drift_nm = gradient_K * mod.drift_pm_K / 1000
    tolerable_K = mod.tolerance_nm * 1000 / mod.drift_pm_K
    return {
        "drift_nm": drift_nm,
        "tolerable_K": tolerable_K,
        "channels_crossed": drift_nm / cfg.channel_spacing_nm,
        "stable": drift_nm <= mod.tolerance_nm,
    }


def evaluate_modulator(cfg: OpticalConfig, mod: Modulator,
                       gradient_K: float, closed_loop: bool = False) -> dict:
    """All four constraints for one modulator under one thermal gradient."""
    lb = link_budget(cfg, mod)
    ts = thermal_stability(cfg, mod, gradient_K)
    eb = energy_budget(cfg, mod, gradient_K, closed_loop)

    n_devices = cfg.n_waveguides() * cfg.n_wavelengths
    area_mm2 = n_devices * mod.footprint_um2 / 1e6
    area_ok = area_mm2 <= cfg.photonic_area_budget_mm2

    n_tuned = n_devices * (2 if mod.kind == "resonant" else 1)
    correction_K = 0.0 if ts["stable"] else (
        gradient_K * (0.2 if closed_loop else 1.0))
    tuning_W = mod.tuning_mW_per_K * correction_K * 1e-3 * n_tuned

    rate = min(cfg.rate_per_channel_Gbps, mod.max_rate_Gbps)
    bw_TBps = cfg.n_waveguides() * cfg.n_wavelengths * rate / 8 / 1000

    return {
        "modulator": mod.name,
        "margin_dB": lb["margin_dB"], "link_closes": lb["closes"],
        "drift_nm": ts["drift_nm"], "thermally_stable": ts["stable"],
        "area_mm2": area_mm2, "area_ok": area_ok,
        "tuning_W": tuning_W,
        "e_bit_pJ": eb["TOTAL"], "vs_electrical": eb["vs_electrical"],
        "bandwidth_TBps": bw_TBps,
        "viable": lb["closes"] and ts["stable"] and area_ok,
    }


def minimum_laser_power(cfg: OpticalConfig, mod: Modulator,
                        candidates=None) -> float:
    """
    Lowest launch power that still clears the engineering margin.

    The baseline 30 mW figure carried roughly 7 dB of unused margin.
    Trading that margin for laser power halves the dominant energy term.
    """
    if candidates is None:
        candidates = np.arange(30.0, 1.0, -0.5)
    best = candidates[0]
    for p in candidates:
        trial = OpticalConfig(**{**cfg.__dict__, "laser_power_mW": float(p)})
        if link_budget(trial, mod)["closes"]:
            best = float(p)
        else:
            break
    return best
