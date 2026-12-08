# Presenter script · "Coordinated Updates for Autonomous Systems"

Narration and viewing guide for `docs/demo-atec-animation-v3.html` (ATEC
demo, December 3, 2026). The animation runs 66 s and tells one story in five
chapters: what a System is, how it is updated component by component, what
happens when a component fails, how the fix is delivered (Test → Fix → Test)
and what that looks like at fleet scale. Every chapter closes with the
capability from the ATEC demonstration brief (section 8) it illustrates.

Everything on screen is what the simulator does with
`config/config.atec-demo.yaml` against Hosted Mender: same IDs, same
`component_type`s, same manifests and the same injected failure
(`fault_injection`: `UAS-0142`, `lidar-payload`, `uas-lidar-v2`). The
animation uses the real Mender UI theme (primary `#337a87`, secondary
`#5d0f43`, Lato) and the official Mender logo.

## Using the player

| Control | What it does |
|---|---|
| **Demo** | *Full story* or a single chapter. Playback stops on the last frame of the selection (play again restarts it). Keys `1`–`5`; `0` returns to *Full story*. |
| **Drone** | LIDAR (`UAS-0142`), RADAR (`UAS-0162`) or EO/IR (`UAS-0182`). Changes payload, system type, manifests and the affected fleet group. |
| **UGV** | `light` (Lancer-class on a Ranger XD 1500, 9 modules, with launcher) or `logistics` (LMTV retrofit kit, convoy, 7 modules). |
| ⏮ · **Next chapter ⏭** | Previous / next chapter (`↑` / `↓`). With a chapter selected, the selection moves with it and playback resumes; the button turns green when the current chapter has reached its last frame. |
| −5s / +5s | Back / forward (`←` / `→`). |
| ▶ / ⏸ | Play / pause (`space`). |
| Slider | Drag to any instant; the amber marks are the chapters. |
| Speed | 0.5× to narrate calmly, 2× to recap. |
| ⛶ | Full screen (`f`). |

By URL: `?t=22` opens paused on that frame, `?demo=c2` opens on a chapter
(`?demo=c1&t=0` = chapter 1, paused, ready to present), `?loop` restarts the
selection instead of holding the last frame (kiosk), `?drone=radar&ugv=logistics`
picks variants, `?capture` hides the bar (for video export through
`window.renderAt(t)`).

## What is on screen (all the time)

- **Left:** the *Fleet Update Server* (Hosted Mender, enterprise plan) with
  the current deployment status below it, and the **Manifest card**: for
  each `component_type`, the version **currently** installed on the vehicle
  (green once it matches, amber while behind), the *target* version from
  the manifest and the update **order**. The highlighted row is the
  component being updated at that moment; CURRENT follows the update row
  by row and falls back to v1 on a rollback. In the real console the two
  columns live in different places: CURRENT in the device's System tab,
  TARGET in the Release.
- **Centre/right, the System box:** one *system*-tier device. The dark box
  is the **host** (mission computer on the drone, autonomy compute on the
  UGV): the only part with connectivity, it runs mender-client +
  mender-orchestrator on an A/B rootfs. The white boxes are the
  **components**, each with its bus (UART, CAN, Ethernet, SMBus, IPC, USB),
  its order badge and a *pill* with the installed version. Grey lines are
  the buses; the one that turns dark with a packet travelling is in use.
- **Above the box:** `installed manifest` (the version of the whole set) and
  `mission_status` (`mission-ready` / `updating`), the two
  inventory attributes the console uses to filter the fleet.
- **Bottom:** the caption band with the key message of the moment.

Pill colour code: light grey = current version, untouched; white with "…"
= installing; dark = updated; red with ✗ = commit failed; amber = restored
by rollback. The vehicle icon takes the colour of the outcome (amber on
rollback, green once converged). Rotors and wheels turn only while the
vehicle is `mission-ready`: they stop as soon as the update starts, stay
still through the rollback, and turn again once the vehicle is back on a
consistent manifest. They keep turning while the animation is paused.

## Chapter 1 · Anatomy of a drone (0:00–0:09)

**On screen.** `UAS-0142`, type `quad-x-lidar`, with its 8 component types:
mission computer (order 10, host), flight controller (20), the 4 ESCs (25,
one `component_type` with four instances), GNSS/INS (30), datalink (40), BMS
(50), LIDAR payload (60) and kinetic system (70). At 4 s the manifest card
`uas-lidar-v2` appears. At 7 s a packet travels from the server to the
mission computer.

**Say.**
> "To Mender this drone is not a device: it is a *System*. The mission
> computer is the only part that talks to the server, and behind it sit ten
> subcomponents with their own firmware, each on its own bus. Today the
> whole fleet is on a known baseline, `uas-lidar-v1`, and the server knows
> the exact version of every component of every drone."
>
> "A Manifest declares the complete target state: which version each
> component type must have and in which order it is applied. It is the unit
> of deployment. The server only serves it to Systems of that
> `system_type`, and only the host receives it, over outbound HTTPS."

**ATEC capability:** *Establishment of known software baselines* and
*Secure and coordinated software delivery*.

## Chapter 2 · Update, failure and rollback (0:09–0:27)

**On screen.** The orchestrator applies the manifest in order: the mission
computer first (new rootfs on partition B), then each component over its
bus, with the manifest row highlighted and the packet running along the
line. At 18 s the LIDAR payload (`PL-0142`) **fails to commit**: red box, ✗.
At 20 s the **rollback in reverse order** starts: BMS, datalink, GNSS, ESCs,
flight controller and mission computer go back to v1 in amber. The server
records *failure*; once the rollback completes the drone is a normal v1
drone again: rotors turning, `mission_status: mission-ready · rolled back
to uas-lidar-v1`. Only the amber pills remain as the trace of what was
restored.

**Say.**
> "The order is not cosmetic: the host first, because it orchestrates;
> then the rest, each through its interface. If everything commits, the set
> is on v2."
>
> "Here the payload does not commit. The orchestrator does not leave the
> drone half-done: it undoes, in reverse order, everything it had already
> updated. The drone returns exactly to `uas-lidar-v1`, a known state, and
> keeps operating as it did before the update. No drone is ever left with
> half an update."
>
> "And the server records the failure with the culprit: the component, the
> version it tried, and what was restored. That is what the auditor sees."

**ATEC capability:** *Recovery from an unsuccessful software update* and
*Centralized deployment visibility and auditability*.

**Presenter note.** In the live demo the failure is not random: the
simulator's `fault_injection` forces it (`times: 1`). In this chapter the
drone chosen in the selector is the one that fails.

## Chapter 3 · Fix: Test → Fix → Test (0:27–0:40)

**On screen.** The card switches to `uas-lidar-v2.1`, with the payload row
marked green ("firmware fixed"). New packet server → host and the same
ordered process, faster; this time every component commits. Green checks,
green drone, `installed manifest: uas-lidar-v2.1`, `mission_status:
mission-ready`.

**Say.**
> "The fix is a new manifest, v2.1, with the payload firmware corrected.
> Nothing is patched by hand: it is deployed first to the drone that failed,
> as the test phase. Same process, same order, and this time it converges.
> The drone is intact on v2.1 and *mission-ready* again."
>
> "That is Test-Fix-Test as ATEC defines it, with the loop closed in
> software: the evidence of the failed test, the versioned fix and the
> re-test all live in the server's history."

**ATEC capability:** *Controlled software deployment and version
management* and *Potential alignment with ATEC's Test-Fix-Test
methodology*.

## Chapter 4 · UGV with a modular kit (0:40–0:54)

**On screen.** The System box switches to `UGV-L-001` (or `UGV-C-001` with
*logistics* selected). The host is the autonomy compute (FC180-class); the
modules are the autonomy stack (AutoDrive-class), drive-by-wire, lidar, 4D
radar, EO/IR camera, comms (Vektor-class, with mesh / LTE / SATCOM), C2
(TerraLink-class) and, on the light variant, the 10-rail UAS launcher; the
logistics variant adds a goTenna-class mesh radio. The light variant follows
the public Lancer spec (forterra.com/lancer). Manifest
`ugv-light-v2` applied in order, no failure, converging to green.

**Say.**
> "The same model works on the ground. This UGV carries a modular autonomy
> kit like Forterra's: independent modules from different suppliers, each
> with its own software. To Mender it is a System with a compute as host
> and every module as a component."
>
> "One manifest keeps the entire kit coherent: autonomy, drive-by-wire,
> perception, communications, C2 and effector, in the order the integrator
> defined. And with the same rollback guarantee if anything fails."

**ATEC capability:** *Secure and coordinated delivery across a
representative fleet of autonomous systems* (heterogeneous: air and
ground).

## Chapter 5 · Fleet (0:54–1:06)

**On screen.** Below the UGV the fleet strip appears: 26 Systems in 5
dynamic groups by `system_type` (6 LIDAR, 6 RADAR, 6 EO/IR, 4 light UGVs, 4
logistics UGVs). The drone from chapter 3 is already on v2.1 with a check;
phase 2 brings v2.1 to the other five in its group, and `ugv-light-v2` to
the other three light UGVs. The other groups stay on v1, green, rotors
turning. On the left, the counter "Systems on target: 26/26" and the audit
summary.

**Say.**
> "Now the same story at scale. The deployment went only to the LIDAR group
> and only to the light UGV group: the RADAR, the EO/IR and the logistics
> vehicles never noticed. They kept polling, reporting inventory and
> standing mission-ready throughout the rollout."
>
> "At the end, 26 of 26 on their target manifest, with four deployments in
> the audit log, one documented rollback and zero half-applied systems."

**ATEC capability:** *Continued availability of unaffected systems during
deployment activities*, closing with all seven capabilities in one caption.

## Capability → moment map

| Capability (ATEC brief §8) | Where it shows | Time |
|---|---|---|
| Known baselines | Manifest card v1 + per-component versions | 0:00–0:07 |
| Secure, coordinated delivery | Packet server → host; outbound HTTPS, signed artifacts | 0:07–0:09 and 0:40–0:54 |
| Controlled deployment and version management | Manifest v2 → v2.1, test phase before the group | 0:27–0:40 |
| Recovery from a failed update | Payload failure and reverse rollback | 0:18–0:27 |
| Continued availability of unaffected systems | Fleet strip: groups that do not receive the deployment | 0:54–1:06 |
| Visibility and auditability | Server status, culprit reported, audit counter | 0:24–0:27 and 1:01–1:06 |
| Test-Fix-Test | Chapters 2 → 3 → 5 (phase 1, phase 2) | 0:09–0:40, 0:57–1:02 |

## What is real and what is illustrative

- **Real** (verified against Hosted Mender and reproduced by the
  simulator): *system* tier, `system_type`, manifests with
  `component_types` and `update_strategy.order`, ordered updates,
  coordinated rollback with logs naming the component, inventory with a
  version per component, dynamic groups by attribute, deployments per
  group and in phases, `mission_status` as an inventory attribute.
- **Illustrative:** the UGV module names ("AutoDrive-class",
  "Vektor-class") are architecture references, not integrations; timings
  are compressed (a real update takes minutes, not seconds); the "packet"
  running along the bus stands for the orchestrator interface installing
  the component artifact.
