# OloidRollerLab

**OloidRollerLab — Paul Schatz Developable Rolling-Sculpture & Net CAD Kit** is a zero-dependency, local-only mathematics studio and printable CAD kit for the oloid discovered by Paul Schatz in 1929.

The project is intentionally self-contained: plain HTML/CSS/JavaScript for the studio, and only the Python standard library for CAD generation and verification. It has no CDN, package install, analytics, network service, cloud account, registration step, deployment step, or submission automation.

> **CAD-render-only honesty boundary:** every printed-part description in this repository is a design specification or CAD render/mesh audit. No physical printing, measuring, photographing, operational testing, contest registration, or contest submission is claimed here.

## Mathematical object

The oloid is the convex hull of two congruent radius-`r` circles in perpendicular planes. Each circle passes through the other's center, so the center separation is exactly `r`.

This repository uses the Dirnböck–Stachel coordinate model:

```text
kA: x² + (y + r/2)² = r²,       z = 0
kB:       (y - r/2)² + z² = r², x = 0
```

The exposed circular arcs span `4π/3`. Their corresponding tangent points are joined by straight rulings. Exact properties implemented and tested:

```text
surface area      A = 4πr²              (same as a sphere of radius r)
volume            V ≈ 3.0524184684r³
closed volume     V = (2/3)(2E(3/4)+K(3/4))r³, elliptic-parameter notation
ruling length     |AB| = √3 r            exactly constant
Gaussian curvature K = 0                 intrinsically flat/developable
overall size      3r × 2r × 2r
```

`cad/oloid_math.py` contains second-order Taylor-jet differential geometry, elliptic-integral volume evaluation, Gaussian-curvature evaluation, intrinsic net integration, and a quasi-static tangent-plane rolling/wobble model. The endpoint rolling crease is regularized by a documented `1e-7` radian one-sided limit; the wobble model is kinematic, not a friction or dynamics simulation.

## Included artifacts

| file | purpose | triangles | bytes | signed mesh volume |
|---|---|---:|---:|---:|
| `stl/oloid_half_a.stl` | flat-datum z-positive print half with three snap sockets | 14,850 | 742,584 | 33,077.781934 mm³ |
| `stl/oloid_half_b.stl` | intentionally byte-identical second half | 14,850 | 742,584 | 33,077.781934 mm³ |
| `stl/oloid_full_reference.stl` | closed mathematical reference surface | 24,572 | 1,228,684 | 66,862.573908 mm³ |
| `stl/snap_pin.stl` | one hollow annular snap/alignment pin | 3,328 | 166,484 | 113.647084 mm³ |
| `stl/snap_pins_x3.stl` | three separated pins on one print plate | 9,984 | 499,284 | 340.941253 mm³ |
| `stl/display_cradle.stl` | one-piece tabletop display cradle | 6,464 | 323,284 | 42,661.320071 mm³ |

Default radius: `r = 28 mm`, giving an `84 × 56 × 56 mm` reference oloid. Every artifact fits within a `180 × 180 mm` bed footprint.

Current deterministic SHA-256 digests:

```text
oloid_half_a/b        31b582ffb666ff712e4430640b0f9661ecae20c8e20cdaffab4d1107a7f23fae
oloid_full_reference  10b953a4883594a05fe5c8022854fa757b17821d6b4c2dc7a49c6668af62cdf2
snap_pin              8e4084699ee03dd54fd8f6e450079e31f4593ba12062756039a51d6221357300
snap_pins_x3          22ccb32368be95c8f90992c46a04665e16e4cb4aa3eb3f3d1a6c969d096cf382
display_cradle        3a243e647cfd19ffcb576c6a317d081f02531847ee767c4aa5c26ef0c028b5a7
```

The full reference mesh area is `9,835.218265 mm²`, within 0.18% of the exact `4πr² = 9,852.034562 mm²`; its volume is within 0.22% of the exact closed-form value. These are mesh-convergence metrics, not claims about physical plastic.

## Why the two half files are identical

The z-positive and z-negative halves are mirror images. When the second printed half is turned over for assembly, a rotation about the in-plane `y` axis also mirrors `x`. Both the oloid and its three-socket layout are symmetric under that `x` mirror. Consequently, one printable half STL used twice is mathematically correct; generating a superficially different mirrored file would add bytes but no new geometry.

## Snap-fit design intent

The sockets are blind annular snap cavities opening on the split plane. Separate hollow double-ended pins are used deliberately: a rigid peg protruding normal to a flat mating face cannot also lie below that face during flat-side-down printing. Separate pins preserve the flat zero-support datum of both oloid halves.

Nominal radial design values:

```text
pin stem radius       2.20 mm
pin barb radius       2.75 mm
pin nose radius       1.75 mm
pin hollow bore       0.95 mm radius
socket entry radius   2.55 mm  → 0.35 mm radial stem clearance
socket groove radius  3.10 mm  → 0.35 mm radial barb clearance
socket bottom radius  2.15 mm  → 0.40 mm radial nose clearance
barb deflection       0.20 mm nominal at the entry rim
socket depth          4.80 mm
pin half-length       4.20 mm, leaving 0.60 mm bottom travel clearance
```

Circular socket polygons are circumradius-compensated so their flats are tangent to the ideal circular boundary. This is an FDM clearance design rule, not a measured fit guarantee. Real results depend on material, calibration, orientation, cooling, and printer tolerances.

## Printing orientation design

The two oloid halves and the cradle have a flat `z=0` print datum. The sockets open on that datum and their interior roofs are small bridge spans. The pins print vertically as separate hollow bodies; a brim is a reasonable optional adhesion aid, but no support structure is part of the design intent. These statements are CAD printability reasoning only, not physical print claims.

The cradle is a continuous heightfield solid with a transverse valley and raised end zones. It is for tabletop display and restraint, not a precision bearing or safety enclosure.

## Open the offline studio

Open `index.html` directly in a browser. No server is required in normal browsers.

The studio includes:

- pseudo-3D HTML5 Canvas rolling animation with orbit/zoom controls
- treadmill-table wobbling roll visualization
- highlighted exact constant-length rulings
- center-of-mass height and lateral-wobble plot
- mirrored intrinsic paper-net developments
- deterministic local SVG net export
- startup and on-demand geometric self-test
- deterministic 30-second judge demo with cancel and replay controls

## Regenerate CAD

```bash
python3 cad/generate_oloid.py
```

Useful parameters:

```bash
python3 cad/generate_oloid.py --radius-mm 32 --t-samples 193 --v-samples 33
```

Radii below 24 mm are rejected because the snap sockets no longer fit robustly; radii with `3r > 180 mm` are rejected because the full sculpture would exceed the bed footprint.

`cad/oloid_reference.scad` is a compact parametric inspection reference. The authoritative validated STL writer is `cad/generate_oloid.py`.

## Run verification

```bash
python3 -m unittest
```

The suite verifies:

- exact constant ruling length `√3r`
- surface-area scaling `4πr²`
- closed-form elliptic-integral volume and mesh-volume convergence
- machine-precision zero Gaussian curvature away from endpoint singularities
- exact intrinsic development metric residuals
- deterministic center-of-mass wobble bounds
- binary STL byte structure, triangle counts, normals, positive volumes, watertight edge pairing, print datums, and bed bounds
- byte-identical regeneration
- designed snap clearances of at least 0.30 mm radially
- offline CSP and dependency hygiene
- real headless-Chrome startup behavior when Chrome is available
- documentation honesty and absence of hardcoded local paths or fabricated build evidence

## Contest and scope boundary

This repository is a local artifact kit and worksheet scaffold only. It does not submit, register, upload, deploy, or transmit contest materials. Any Instructables entry must be written and submitted by the eligible author, with all required consent and real build evidence handled outside this repository.
