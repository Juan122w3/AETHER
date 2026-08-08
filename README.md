# AETHER — Series-stacked logic with a co-packaged optical memory interface

Coupled models of power delivery, electro-thermal behaviour, optical
interconnect and memory bandwidth for a monolithically stacked accelerator.

The study began by evaluating a 15-tier stack dissipating 10.5 kW over 8 cm².
That configuration was rejected: under an electrical memory interface the
design is bandwidth-limited, and tier counts above four contribute nothing.
Replacing the electrical interface with wavelength-multiplexed optics lifts
that constraint and reverses the conclusion.

Both results are reported. The rejection is documented in the same detail as
the recovery.

---

## Status and scope

**Exploratory work by an independent researcher. Not validated.**

Every input parameter is a declared estimate or a range; none is calibrated
against measured silicon. The models demonstrate internal consistency and
support relative comparisons between topologies. They do not predict absolute
performance and are not evidence of manufacturability.

Two parameters carry most of the weight in the headline figures and are the
least justified: `freq_factor` (achievable clock of a MoS₂ channel relative
to silicon) and `density_factor` (logic density). Both are annotated `[EST]`
in the source. If `freq_factor` is 0.50 rather than the 0.75 assumed in the
aggressive configuration, dense-compute throughput falls by a third and the
comparison against current hardware no longer holds.

Provenance is annotated throughout as `[SPEC]` design choice, `[EST]`
reasoned estimate, `[LIT]` published value.

---

## Part one — power delivery and thermal behaviour

### 1. Parallel power delivery fails on geometry, not resistance

At 10.5 kW and 0.75 V a parallel configuration draws **14,000 A**. With a
200 mA per-C4 electromigration limit, counting supply and return, this
requires **175 bumps/mm²** against a physical ceiling of 44 at 150 µm pitch —
before a single signal pad is placed.

| Tiers | Current | Bumps/mm² | Occupancy | R_PDN budget |
|---|---|---|---|---|
| 1 | 14,000 A | 175.0 | 394 % | 0.05 µΩ |
| 4 | 3,500 A | 43.8 | 98 % | 0.86 µΩ |
| 8 | 1,750 A | 21.9 | 49 % | 3.43 µΩ |
| 15 | 933 A | 11.7 | 26 % | 12.06 µΩ |

Since I ∝ 1/N, tolerable PDN resistance scales as N². Series stacking is a
requirement of this design, not an optimisation.

### 2. Leakage bounds the equilibrium below breakdown

With one tier at reduced activity, solving for equal tier currents subject to
Σvₖ = V_total gives an overvoltage that **saturates at +227 mV** even at zero
activity. Subthreshold leakage grows exponentially and meets the common stack
current below the assumed 1.10 V breakdown threshold.

The failure mode is timing violation and accelerated TDDB wearout, not a
destructive event. This reproduces the mechanism in Chauviere & Stevens (2024).

### 3. Series stacking inverts the sign of differential thermal feedback

Which quantity is shared between tiers determines the sign of the loop:

- **Parallel** — tiers share V. A hotter tier leaks more at fixed voltage and
  dissipates **more**. Positive feedback.
- **Series** — tiers share I. A hotter tier needs **less** voltage to carry
  the common current and dissipates **less**. Negative feedback.

| T (K) | dP/dT parallel | dP/dT series | L parallel | L series |
|---|---|---|---|---|
| 350 | +4.10 W/K | −2.03 W/K | +0.615 | −0.304 |
| **370** | +13.02 W/K | −3.60 W/K | **+1.954** | −0.540 |
| 410 | +131.27 W/K | −11.28 W/K | +19.691 | −1.692 |

Parallel crosses L = 1 between 350 and 370 K; series stays negative throughout.

**Caveat.** This applies to the *differential* mode only. Under uniform
heating both topologies share the same runaway threshold, since the common
current rises to hold the fixed total voltage. The mechanism is equivalent to
emitter ballasting in bipolar devices (Gao et al., 1991) applied at the
architectural tier level, and this is prior art rather than a contribution.

---

## Part two — the optical memory interface

### 4. Modulator selection is decided by thermal stability

Resonant modulators drift roughly 80 pm/K. On a 0.8 nm channel grid this
allows about 1 K of gradient. The series stack has a 15.7 K vertical gradient.

| Modulator | Drift | Tuning power | Area | pJ/bit | Status |
|---|---|---|---|---|---|
| Silicon microring | 1.26 nm | 1135 W | 36 mm² | — | unstable |
| Graphene-on-ring | 1.26 nm | 1135 W | 27 mm² | — | unstable |
| Mach-Zehnder (Si) | 0.01 nm | 0 W | 18,080 mm² | — | area |
| Graphene Mach-Zehnder | 0.01 nm | 0 W | 3,616 mm² | — | area |
| Ge electro-absorption | 6.28 nm | 142 W | 5 mm² | — | unstable |
| **Graphene EAM** | **2.35 nm** | **0 W** | **9 mm²** | **2.98** | **viable** |

Mach-Zehnder devices are thermally immune but exceed the photonic area budget
by roughly sixty times. Graphene electro-absorption tolerates the gradient
through its broad absorption edge, requires no tuning power, and fits.

### 5. Laser power dominates, and the baseline was over-designed

A 30 mW launch carried **+6.9 dB of unused margin**. Trading it:

| Launch power | Margin | Laser | Total | vs electrical |
|---|---|---|---|---|
| 30 mW | +6.9 dB | 4.00 | 4.98 | 2.49× |
| **15 mW** | **+3.9 dB** | **2.00** | **2.98** | **1.49×** |
| 12 mW | +2.9 dB | — | — | fails |

Halving launch power cuts energy per bit by 40 %. The laser remains ~67 % of
the budget because wall-plug efficiency is low:

| Laser efficiency | pJ/bit | vs electrical |
|---|---|---|
| 15 % (commercial) | 2.98 | 1.49× |
| **30 %** | **1.98** | **0.99× — beats electrical** |
| 40 % (laboratory DFB) | 1.73 | 0.87× |

The break-even point sits near 30 % wall-plug efficiency, within reach of
demonstrated laboratory devices though not of commercial catalogue parts.

### 6. Shoreline density is where optics wins

| | Bandwidth per die perimeter |
|---|---|
| Electrical (18 pins/mm × 8 Gb/s) | 2.0 TB/s |
| Optical (5650 waveguides × 16λ × 50 Gb/s) | **565 TB/s** |
| Ratio | **278×** |

Shoreline capacity is not memory bandwidth. Filling 565 TB/s would require
roughly 280 HBM4 stacks drawing 8.5 kW. What optics actually enables is
**disaggregation**: memory no longer has to sit beside the die, so stack count
is bounded by system cost rather than by package perimeter.

---

## Part three — design space

### 7. Tier count matters again

Under the electrical interface, the tier sweep was flat from 4 to 24 — the
design was bandwidth-limited and extra logic sat idle. With optics:

| Tiers | Area limit | Power limit | Effective | Binds | GEMM |
|---|---|---|---|---|---|
| 4 | 4.00 P | 8.82 P | 4.00 P | area | 5.9× |
| 8 | 8.00 P | 8.82 P | 8.00 P | area | 11.7× |
| **9** | — | — | — | **crossover** | — |
| 12 | 12.00 P | 8.82 P | 8.82 P | power | 12.9× |
| 16 | 16.00 P | 8.82 P | 8.82 P | power | 12.9× |

At a fixed 3 kW, area and power limits cross at **N = 9**. Beyond that the
power budget is exhausted. Raising the power budget moves the crossover up.

### 8. Configurations

| Configuration | Tiers | Power | Peak | Binds | W/cm² | Bumps | GEMM | LLM inference |
|---|---|---|---|---|---|---|---|---|
| Conservative | 4 | 3 kW | 4.0 P | area | 375 | 12.5 | 5.9× | 234× |
| Balanced | 8 | 5 kW | 9.6 P | area | 625 | 10.4 | 16.6× | 733× |
| **Aggressive** | **12** | **8 kW** | **23.4 P** | area | 1000 | 11.1 | **46.8×** | **733×** |
| Physics ceiling | 16 | 13.6 kW | 40.0 P | power | 1700 | 14.2 | 85.3× | 2070× |

Speedups are against the desktop reference. The physics ceiling sits exactly
at the published two-phase microchannel cooling record and should be read as
a bound, not a design.

Constraint check for the aggressive configuration:

| Constraint | Value | Limit | Status |
|---|---|---|---|
| Compute (area vs power) | 23.4 PFLOPS | 23.5 PFLOPS | area-bound, at the edge |
| Bump density | 11.1 /mm² | 22.2 /mm² | ok |
| Cooling | 1000 W/cm² | 1700 W/cm² | ok |

### 9. Against a datacentre accelerator

Reference part: 9 PFLOPS dense FP4, 8 TB/s, 1000 W.

| Configuration | LLM inference | Batch 32 | Training | Dense GEMM |
|---|---|---|---|---|
| Balanced (5 kW) | 25.0× | 17.3× | 1.9× | 0.9× |
| Aggressive (8 kW) | 25.0× | 25.0× | 5.5× | 2.6× |

The advantage in inference comes from bandwidth, not compute: the reference
part is bounded by an 8 TB/s electrical interface, while the optical link
supplies 200 TB/s.

**Performance per watt is 0.33× the reference part.** Absolute throughput is
higher; efficiency is not. In deployments where energy cost dominates, this
design loses.

---

## Architecture summary

| Subsystem | Choice | Rationale |
|---|---|---|
| Topology | 12 tiers, series-connected | 889 A input; PDN tolerance scales as N² |
| Channel | MoS₂ / WSe₂ monolayer | Bandgap suppresses source-drain tunnelling |
| Contacts | Bi or Sb semimetal | Reduced Schottky barrier, ~120 Ω·µm |
| Fine interconnect | Ru, semi-damascene | Low ρ·λ; demonstrated at 16 nm pitch |
| Inter-tier vias | In-situ grown MWCNT bundles | Electromigration-immune |
| Cooling | Two-phase microchannels, R1234ze | 1000 W/cm² against a 1700 record |
| Fault protection | Distributed per-tier clamp | 600 ns response, not sub-ns |
| Memory interface | Graphene EAM, 16λ WDM, 15 mW | 278× shoreline density |
| Memory | 32–100 HBM4 stacks, disaggregated | Enabled by optical reach |

### Materials evaluated and rejected

- **Carbyne** — synthesis record unchanged since 2016; end-to-end conductance
  never measured by anyone.
- **Borophene / borophane** — exists only adsorbed on metal substrates or as
  a bulk crystal surface; hydrogenation solves ambient stability but not
  transfer or patterning; no published line resistance.
- **Laser-induced graphene as conductor** — four orders of magnitude below
  copper, 12 µm resolution floor. Reassigned to decoupling capacitance.
- **AlCl₄⁻-intercalated DWCNT fibre** — 41 % of copper conductivity; chlorine
  incompatible with BEOL. Reassigned to external power harness.
- **Liquid metals** — gallium contaminates silicon; NaK ignition risk.
- **Resonant optical modulators** — 1 K stability requirement, unattainable in
  a kilowatt stack.

---

## Open problems

- **Experimental calibration.** No parameter is validated against silicon.
- **Laser efficiency.** Break-even against the electrical interface requires
  30 % wall-plug efficiency; commercial parts deliver 10–20 %.
- **Graphene transfer.** CVD growth on catalytic copper followed by transfer
  remains the manufacturing bottleneck for graphene photonics.
- **MoS₂ maturity.** The published state of the art is a 5,900-transistor
  RISC-V processor (Fudan, *Nature*, 2025). This design assumes ~10¹¹.

---

## Repository contents

| File | Contents |
|---|---|
| `stack_model.py` | Power delivery, voltage balancing, electro-thermal, roofline |
| `optical_model.py` | Link budget, energy budget, shoreline, thermal stability |
| `design_space.py` | Tier sweep, configurations, constraint checks |
| `reproduce.py` | Regenerates every number quoted above |
| `make_figures.py` | Regenerates every figure |
| `figures/` | Model output plots |

### Figures

All figures are **model outputs, not measurements**, and each carries a
footer stating so.

| File | Shows |
|---|---|
| `01_bump_feasibility.png` | Why parallel delivery fails on geometry |
| `02_leakage_equilibrium.png` | Overvoltage saturating below breakdown |
| `03_thermal_feedback_sign.png` | dP/dT sign inversion, series vs parallel |
| `04_modulator_selection.png` | Thermal drift and footprint of six modulators |
| `05_laser_optimisation.png` | Unused link margin traded for launch power |
| `06_energy_budget.png` | Energy breakdown and the efficiency break-even |
| `07_shoreline_density.png` | Optical versus electrical edge bandwidth |
| `08_tier_sweep.png` | The tier-count conclusion reversing under optics |
| `09_configurations.png` | Performance and thermal cost of each configuration |
| `10_vs_datacentre.png` | Comparison against a current accelerator |

### Running

```bash
pip install numpy scipy matplotlib
python reproduce.py      # all numbers, ~3 minutes
python make_figures.py   # all figures
```

### Numerical notes

Three defects were found and corrected during development, recorded here
because they shaped how the solvers are written:

1. The series voltage solver initially had inverted bracketing guards. Since
   Σv(I) is increasing in I, the correct early-exit conditions are `f(lo) > 0`
   and `f(hi) < 0`. The reversed form returned I = 0.
2. The thermal network was first integrated with explicit Euler at a step
   larger than the vertical coupling time constant (C_th·R_vert/2 ≈ 80 µs).
   It diverged with an alternating spatial pattern and produced negative
   temperatures. The solver now uses LSODA.
3. The fault-clamp requirement was originally stated as sub-nanosecond. That
   used the timing-window drift time rather than the breakdown margin; the
   correct figure is roughly 600 ns, which ordinary comparator circuits meet.

The series operating-point solve uses vectorised Newton across all N tiers
simultaneously, wrapped in a bisection on log(I). This is roughly 300× faster
than per-tier scalar root-finding and matters because the solve sits inside
the thermal ODE right-hand side.

---

## References

Chauviere, B. and Stevens, K.S. (2024). *Voltage Stacking: A First-Order
Model.* Journal of Low Power Electronics and Applications 14(3).

Gao, G.-B. et al. (1991). *Emitter ballasting resistor design for, and current
handling capability of AlGaAs/GaAs power heterojunction bipolar transistors.*
IEEE Transactions on Electron Devices 38(2).

Gorywoda, J. and Jung, W. (2025). *TickTockStack: In-Datapath Current
Imbalance Elimination Using Clocked Differential Logic in a Voltage Stacked
Vector Processor.* ICCAD.

Jain, S. et al. (2008). *A multistory power delivery technique for 3D
integrated circuits.* ISLPED.

Zou, A. et al. (2020). *Voltage-Stacked Power Delivery Systems: Reliability,
Efficiency, and Power Management.* IEEE TCAD.

---

## Author

Juan Pablo Bellini — Infinity Industries, La Cumbre, Córdoba, Argentina

Corrections and pointers to prior art are welcome. Where a result here is
already established in the literature, I would rather be told than duplicate
effort. Several results in this document were narrowed or withdrawn after
exactly that kind of check.

## License

MIT
