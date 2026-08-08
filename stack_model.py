"""
Series-stacked power delivery for monolithically stacked logic tiers.

This module contains three coupled models:

  1. PowerDelivery   -- current, contact-count feasibility, PDN resistance
  2. VoltageBalance  -- transient tier-voltage balancing (N coupled ODEs)
  3. ElectroThermal  -- leakage-temperature feedback, series vs parallel
  4. ComputeRoofline -- Monte Carlo performance under bandwidth limits

All input parameters are declared as explicit ranges or documented
estimates. None are calibrated against measured silicon. Results
demonstrate internal consistency and relative comparisons; they are not
predictions of absolute performance.

Reference for the leakage-stability mechanism:
  Chauviere, B. and Stevens, K.S., "Voltage Stacking: A First-Order
  Model", J. Low Power Electron. Appl. 14(3), 2024.

The differential thermal result is mechanically equivalent to emitter
ballasting in bipolar devices (Gao et al., 1991), applied at the
architectural tier level.

Author: Juan Pablo Bellini, Infinity Industries, Cordoba, Argentina
License: MIT
"""

from dataclasses import dataclass, field
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

__all__ = [
    "StackConfig", "PowerDelivery", "VoltageBalance",
    "ElectroThermal", "ComputeRoofline",
]


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class StackConfig:
    """
    Physical and electrical configuration of the stack.

    Every field carries a provenance note: [SPEC] is a design choice,
    [EST] is a reasoned estimate, [LIT] is taken from published work.
    """

    # --- Topology -----------------------------------------------------
    n_tiers: int = 15               # [SPEC] logic tiers in series
    p_total_W: float = 10500.0      # [SPEC] total dissipated power
    v_nom_V: float = 0.75           # [SPEC] nominal per-tier supply
    area_mm2: float = 800.0         # [SPEC] die area per tier (8 cm^2)
    f_clk_Hz: float = 1.0e9         # [SPEC] clock frequency

    # --- Leakage model ------------------------------------------------
    # I_leak(v,T) = I0 * exp((v - v_nom)/v_lambda) * 2**((T - T_ref)/T_double)
    leak_fraction: float = 0.10     # [EST] leakage share of nominal current
    v_lambda_V: float = 0.10        # [EST] voltage scale of leakage (~x10/230mV)
    T_double_K: float = 12.0        # [EST] temperature for 2x leakage
    T_ref_K: float = 350.0          # [SPEC] reference temperature

    # --- Decoupling and balancing -------------------------------------
    c_node_F: float = 1.6e-6        # [EST] 10% area at 20 fF/um^2
    shunt_tau_s: float = 5.0e-9     # [EST] on-die analog shunt bandwidth
    shunt_gain_A_per_V: float = 2.0e4
    shunt_imax_A: float = 200.0

    # --- Reliability limits -------------------------------------------
    v_window_V: float = 0.05        # [SPEC] timing specification window
    v_breakdown_V: float = 1.10     # [EST] severe TDDB threshold

    # --- Thermal network ----------------------------------------------
    T_coolant_K: float = 330.0      # [SPEC]
    r_vert_K_per_W: float = 0.008   # [EST] tier-to-tier conduction
    c_th_J_per_K: float = 0.02      # [EST] tier heat capacity

    # --- Packaging ----------------------------------------------------
    i_per_bump_A: float = 0.20      # [LIT] C4 electromigration limit
    bump_pitch_mm: float = 0.150    # [LIT] typical fine-pitch C4

    def __post_init__(self):
        self.v_total_V = self.n_tiers * self.v_nom_V
        self.i_stack_A = self.p_total_W / self.v_total_V
        self.i_leak0_A = self.leak_fraction * self.i_stack_A
        # Effective switched capacitance calibrated so that activity
        # factor alpha = 1 reproduces the nominal stack current.
        i_dyn = self.i_stack_A - self.i_leak0_A
        self.c_sw_F = i_dyn / (self.v_nom_V * self.f_clk_Hz)


# =============================================================================
# 1. Power delivery and contact feasibility
# =============================================================================

class PowerDelivery:
    """Static analysis of input current, contact count and PDN resistance."""

    def __init__(self, cfg: StackConfig):
        self.cfg = cfg

    def stack_current(self, n_tiers=None) -> float:
        """Input current for a given number of series tiers."""
        n = n_tiers or self.cfg.n_tiers
        return self.cfg.p_total_W / (n * self.cfg.v_nom_V)

    def bump_density(self, n_tiers=None) -> float:
        """
        Required power bumps per mm^2, counting supply and return.

        Compare against max_bump_density() -- if the requirement exceeds
        the physical maximum, the design is infeasible on geometry alone,
        independent of any electrical consideration.
        """
        i = self.stack_current(n_tiers)
        return (2.0 * i / self.cfg.i_per_bump_A) / self.cfg.area_mm2

    def max_bump_density(self) -> float:
        """Physical ceiling set by bump pitch."""
        return 1.0 / self.cfg.bump_pitch_mm ** 2

    def pdn_resistance_budget(self, loss_fraction=0.01, n_tiers=None) -> float:
        """
        Maximum tolerable PDN resistance for a target dissipation loss.

        R = P_loss / I^2, and since I is proportional to 1/N, the
        tolerance scales as N^2. This is the primary benefit of series
        stacking for power delivery.
        """
        i = self.stack_current(n_tiers)
        return (loss_fraction * self.cfg.p_total_W) / i ** 2

    def summary(self, n_tiers=None) -> dict:
        n = n_tiers or self.cfg.n_tiers
        dens = self.bump_density(n)
        dmax = self.max_bump_density()
        return {
            "n_tiers": n,
            "stack_current_A": self.stack_current(n),
            "bump_density_per_mm2": dens,
            "bump_density_max": dmax,
            "occupancy_fraction": dens / dmax,
            "feasible": dens < dmax,
            "pdn_resistance_budget_ohm": self.pdn_resistance_budget(n_tiers=n),
        }


# =============================================================================
# 2. Voltage balancing (transient)
# =============================================================================

class VoltageBalance:
    """
    Transient model of tier-voltage balancing in a series stack.

    State variables are the N-1 floating internal node voltages and,
    optionally, N-1 shunt regulator currents.

    Node KCL:
        C_node * dV_k/dt = I_(k+1) - I_k + I_shunt_k

    Tier current:
        I_k = alpha_k * C_sw * v_k * f + I_leak0 * exp((v_k - v_nom)/v_lambda)

    The exponential leakage term is what makes the system self-stabilising:
    an underloaded tier rises in voltage until its leakage matches the
    common stack current. This reproduces the mechanism described in
    Chauviere & Stevens (2024).
    """

    def __init__(self, cfg: StackConfig, shunt=True):
        self.cfg = cfg
        self.shunt = shunt
        self.n_internal = cfg.n_tiers - 1
        self.v_nodes_nominal = np.arange(1, cfg.n_tiers) * cfg.v_nom_V

    def tier_current(self, v, alpha):
        """Current through each tier at voltage v and activity alpha."""
        cfg = self.cfg
        v = np.clip(v, 1e-4, None)
        i_dyn = alpha * cfg.c_sw_F * v * cfg.f_clk_Hz
        expo = np.clip((v - cfg.v_nom_V) / cfg.v_lambda_V, -40, 40)
        return i_dyn + cfg.i_leak0_A * np.exp(expo)

    def _tier_voltages(self, v_internal):
        full = np.concatenate([[0.0], v_internal, [self.cfg.v_total_V]])
        return np.diff(full)

    def simulate(self, alpha_fn, t_end=40e-9, n_points=2000):
        """
        Integrate the transient.

        alpha_fn(t) must return an array of N activity factors.
        Returns a dict with time, per-tier voltages and shunt currents.
        """
        cfg = self.cfg
        n_int = self.n_internal
        y0 = np.concatenate([self.v_nodes_nominal, np.zeros(n_int)])

        def rhs(t, y):
            v_int, i_sh = y[:n_int], y[n_int:]
            v = self._tier_voltages(v_int)
            i = self.tier_current(v, alpha_fn(t))
            dv = (i[1:] - i[:-1]) / cfg.c_node_F
            if self.shunt:
                dv = dv + i_sh / cfg.c_node_F
                target = np.clip(
                    cfg.shunt_gain_A_per_V * (self.v_nodes_nominal - v_int),
                    -cfg.shunt_imax_A, cfg.shunt_imax_A)
                di = (target - i_sh) / cfg.shunt_tau_s
            else:
                di = np.zeros(n_int)
            return np.concatenate([dv, di])

        sol = solve_ivp(rhs, (0, t_end), y0, method="Radau",
                        t_eval=np.linspace(0, t_end, n_points),
                        rtol=1e-8, atol=1e-10, max_step=t_end / 200)

        v_tiers = np.column_stack(
            [self._tier_voltages(sol.y[:n_int, i])
             for i in range(sol.y.shape[1])])

        return {"t": sol.t, "v_tiers": v_tiers,
                "i_shunt": sol.y[n_int:, :], "success": sol.success}

    def dc_operating_point(self, alpha):
        """
        Steady state with all tier currents equal and sum(v_k) = v_total.

        This answers the key question: if one tier sustains reduced
        activity, what overvoltage does it settle at? The exponential
        leakage bounds the answer well below breakdown.
        """
        cfg = self.cfg

        def v_for(i_common):
            out = np.zeros(cfg.n_tiers)
            for k in range(cfg.n_tiers):
                g = lambda v: self.tier_current(
                    np.array([v]), np.array([alpha[k]]))[0] - i_common
                if g(1e-4) > 0:
                    out[k] = 1e-4
                elif g(5.0) < 0:
                    out[k] = 5.0
                else:
                    out[k] = brentq(g, 1e-4, 5.0, xtol=1e-12)
            return out

        # f is increasing in I: more current implies higher tier voltages.
        f = lambda li: np.sum(v_for(np.exp(li))) - cfg.v_total_V
        lo, hi = np.log(1e-3), np.log(1e7)
        i_eq = np.exp(brentq(f, lo, hi, xtol=1e-12, maxiter=200))
        return v_for(i_eq), i_eq

    @staticmethod
    def drift_time(cfg: StackConfig, eta: float) -> float:
        """
        First-order time for an activity imbalance to exhaust the voltage
        window, ignoring feedback. Upper bound on severity.

            t = C * dV / dI
        """
        di = eta * cfg.i_stack_A
        return cfg.c_node_F * cfg.v_window_V / di if di > 0 else np.inf


# =============================================================================
# 3. Coupled electro-thermal model
# =============================================================================

class ElectroThermal:
    """
    Coupled electro-thermal model comparing series and parallel topologies.

    Leakage depends on both voltage and temperature. The topology
    determines which quantity is shared between tiers:

      parallel -- all tiers share V. A hotter tier leaks more current at
                  fixed voltage, so it dissipates MORE. Positive feedback.

      series   -- all tiers share I. A hotter tier needs LESS voltage to
                  carry the common current, so it dissipates LESS.
                  Negative feedback.

    Note: this applies to the DIFFERENTIAL mode (one tier relative to its
    neighbours). In common mode, where all tiers heat together, series
    stacking offers no advantage -- the common current rises to maintain
    the fixed total voltage, so total power still grows with temperature.
    """

    def __init__(self, cfg: StackConfig):
        self.cfg = cfg

    def tier_current(self, v, T, alpha):
        cfg = self.cfg
        v = np.clip(v, 1e-4, None)
        i_dyn = alpha * cfg.c_sw_F * v * cfg.f_clk_Hz
        e_v = np.clip((v - cfg.v_nom_V) / cfg.v_lambda_V, -40, 40)
        e_T = np.clip((T - cfg.T_ref_K) / cfg.T_double_K, -40, 40)
        return i_dyn + cfg.i_leak0_A * np.exp(e_v) * 2.0 ** e_T

    def solve_series(self, T, alpha):
        """
        Given a thermal profile, solve for the common current and the
        per-tier voltages satisfying sum(v_k) = v_total.

        Implementation: vectorised Newton for all N scalar monotone
        equations in parallel, wrapped in a bisection on log(I).
        """
        cfg = self.cfg
        T, alpha = np.asarray(T, float), np.asarray(alpha, float)
        g_dyn = alpha * cfg.c_sw_F * cfg.f_clk_Hz
        lk = cfg.i_leak0_A * 2.0 ** np.clip(
            (T - cfg.T_ref_K) / cfg.T_double_K, -60, 60)

        def v_for(i_common):
            v = np.full(cfg.n_tiers, cfg.v_nom_V)
            for _ in range(60):
                e = np.exp(np.clip((v - cfg.v_nom_V) / cfg.v_lambda_V, -60, 60))
                resid = g_dyn * v + lk * e - i_common
                deriv = g_dyn + lk * e / cfg.v_lambda_V
                step = np.clip(resid / np.maximum(deriv, 1e-30), -0.25, 0.25)
                v_new = np.clip(v - step, 1e-5, 6.0)
                if np.max(np.abs(v_new - v)) < 1e-13:
                    return v_new
                v = v_new
            return v

        f = lambda li: np.sum(v_for(np.exp(li))) - cfg.v_total_V
        lo, hi = np.log(1e-3), np.log(1e7)
        if f(lo) > 0:
            return v_for(np.exp(lo)), np.exp(lo)
        if f(hi) < 0:
            return v_for(np.exp(hi)), np.exp(hi)
        i_eq = np.exp(brentq(f, lo, hi, xtol=1e-12, maxiter=200))
        return v_for(i_eq), i_eq

    def tier_power(self, mode, T, alpha=None):
        """Per-tier dissipated power for the given topology."""
        cfg = self.cfg
        if alpha is None:
            alpha = np.ones(cfg.n_tiers)
        if mode == "series":
            v, i = self.solve_series(T, alpha)
            return v * i, v
        v = np.full(cfg.n_tiers, cfg.v_nom_V)
        return v * self.tier_current(v, T, alpha), v

    def loop_gain(self, mode, T_operating, tier=None, r_thermal=0.15,
                  delta_T=0.5):
        """
        Differential thermal loop gain L = (dP/dT) * R_th.

        L > 1 indicates instability. The sign of dP/dT is the key result:
        positive in parallel, negative in series.
        """
        cfg = self.cfg
        k = cfg.n_tiers // 2 if tier is None else tier
        T0 = np.full(cfg.n_tiers, float(T_operating))
        T1 = T0.copy()
        T1[k] += delta_T
        p0, _ = self.tier_power(mode, T0)
        p1, _ = self.tier_power(mode, T1)
        dpdt = (p1[k] - p0[k]) / delta_T
        return {"dP_dT_W_per_K": dpdt, "loop_gain": dpdt * r_thermal,
                "stable": dpdt * r_thermal < 1.0}

    @staticmethod
    def cooling_profile(n, r_face, r_center):
        """
        Parabolic per-tier cooling resistance: best at the outer faces,
        worst at the centre. Represents interior tiers being thermally
        trapped, which is the failure mode specific to 3D stacking.
        """
        x = np.linspace(-1, 1, n)
        return r_face + (r_center - r_face) * (1 - x ** 2)

    def equilibrium(self, mode, r_cooling, t_end=5.0, T_runaway=900.0):
        """
        Integrate the thermal network to steady state.

        Uses LSODA: the system is stiff, with a vertical coupling time
        constant of C_th * R_vert / 2 (~80 us) far below the cooling
        timescale. Explicit integration with dt above that limit diverges
        with an alternating spatial pattern.
        """
        cfg = self.cfg

        def rhs(t, T):
            T = np.clip(T, 250.0, 1200.0)
            p, _ = self.tier_power(mode, T)
            dT = np.zeros(cfg.n_tiers)
            for k in range(cfg.n_tiers):
                q = p[k] - (T[k] - cfg.T_coolant_K) / r_cooling[k]
                if k > 0:
                    q -= (T[k] - T[k - 1]) / cfg.r_vert_K_per_W
                if k < cfg.n_tiers - 1:
                    q -= (T[k] - T[k + 1]) / cfg.r_vert_K_per_W
                dT[k] = q / cfg.c_th_J_per_K
            return dT

        def event(t, T):
            return np.max(T) - T_runaway
        event.terminal, event.direction = True, 1

        T0 = np.full(cfg.n_tiers, cfg.T_coolant_K + 5.0)
        sol = solve_ivp(rhs, (0, t_end), T0, method="LSODA",
                        rtol=1e-8, atol=1e-9, events=event)
        T = np.clip(sol.y[:, -1], 250.0, 1200.0)
        ok = (len(sol.t_events[0]) == 0) and sol.success and T.max() < T_runaway
        p, v = self.tier_power(mode, T)
        eta = np.max(np.abs(p - p.mean())) / p.mean() if ok else np.nan
        return {"T": T, "P": p, "v": v, "converged": ok,
                "gradient_K": np.ptp(T) if ok else np.nan,
                "eta": eta}


# =============================================================================
# 4. Compute and memory roofline
# =============================================================================

@dataclass
class RooflineConfig:
    """
    Monte Carlo parameters. Triangular distributions given as
    (low, mode, high). The reference device is a small desktop
    accelerator; the dense-precision figure is used, not the sparse one.
    """
    ref_flops_dense: float = 500e12
    ref_bandwidth: float = 273e9
    ref_power_W: float = 170.0
    ref_die_mm2: tuple = (150.0, 250.0)

    area_per_tier_mm2: float = 800.0
    n_tiers: int = 15
    power_budget_W: float = 10500.0

    # 2D-material physics derating relative to silicon
    density_factor: tuple = (0.60, 1.00, 1.50)
    freq_factor: tuple = (0.30, 0.50, 0.70)
    utilization: tuple = (0.35, 0.55, 0.75)
    efficiency_factor: tuple = (0.60, 1.00, 1.60)

    # Memory integration
    n_memory_stacks: tuple = (2, 3, 6)
    bw_per_stack: tuple = (1.6e12, 2.0e12, 2.4e12)
    thermal_derate: tuple = (0.50, 0.75, 0.95)


class ComputeRoofline:
    """
    Monte Carlo performance model.

    Peak compute is bounded by BOTH area and power; the effective peak is
    the minimum. Achieved performance then follows the roofline:

        achieved = min(peak * utilization, bandwidth * arithmetic_intensity)

    The dominant finding is that tier count barely affects the result,
    because the design sits deep in the bandwidth-limited regime.
    """

    def __init__(self, cfg: RooflineConfig = None, seed=1):
        self.cfg = cfg or RooflineConfig()
        self.rng = np.random.default_rng(seed)

    def _tri(self, t, n):
        lo, mode, hi = t
        if hi - lo < 1e-12:
            return np.full(n, float(mode))
        return self.rng.triangular(lo, mode, hi, n)

    def sample(self, n=200_000, n_tiers=None):
        c = self.cfg
        tiers = n_tiers or c.n_tiers
        area_total = c.area_per_tier_mm2 * tiers
        ref_die = self.rng.uniform(*c.ref_die_mm2, n)

        peak_area = (c.ref_flops_dense * (area_total / ref_die)
                     * self._tri(c.density_factor, n)
                     * self._tri(c.freq_factor, n))
        peak_power = (c.power_budget_W
                      * (c.ref_flops_dense / c.ref_power_W)
                      * self._tri(c.efficiency_factor, n))

        bandwidth = (np.round(self._tri(c.n_memory_stacks, n))
                     * self._tri(c.bw_per_stack, n)
                     * self._tri(c.thermal_derate, n))

        return {"peak": np.minimum(peak_area, peak_power),
                "peak_area": peak_area, "peak_power": peak_power,
                "bandwidth": bandwidth,
                "utilization": self._tri(c.utilization, n),
                "power_limited": peak_power < peak_area}

    def speedup(self, samples, arithmetic_intensity, ref_utilization=0.75):
        """Speedup over the reference device at the same roofline point."""
        c = self.cfg
        ours = np.minimum(samples["peak"] * samples["utilization"],
                          samples["bandwidth"] * arithmetic_intensity)
        theirs = min(c.ref_flops_dense * ref_utilization,
                     c.ref_bandwidth * arithmetic_intensity)
        return ours / theirs


# Representative workloads with typical arithmetic intensity (FLOP/byte)
WORKLOADS = [
    ("LLM inference, batch 1 (decode)", 1.5),
    ("LLM inference, batch 32", 45.0),
    ("LLM inference, large batch", 300.0),
    ("LLM training (fwd + bwd)", 400.0),
    ("Large dense GEMM", 2000.0),
]
