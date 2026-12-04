# OloidRollerLab Instructables planning worksheet

This is a student-authored planning worksheet, not a finished essay. It is a scaffold for a possible Instructables "Made with Math" or "Art and Sculpture" entry. Fill every blank in your own words only after building, measuring, and photographing real parts.

> **CAD-render-only honesty boundary:** this repository contains CAD, mathematics, and browser renders only. It does not contain evidence of a physical print and does not claim that a physical print exists.

## Eligibility and consent checklist

- [ ] Contest deadlines and age rules checked by the student author: ______
- [ ] Parent/guardian consent requirements checked, if applicable: ______
- [ ] Student understands that this repository does not register or submit anything: ______
- [ ] Final article uses the student's own words and real build evidence: ______

## Student prompt bullets

- Why did you choose an oloid instead of a sphere, cube, torus, or ordinary roller?
  - Student answer: ______
- What does "developable" mean in your own words?
  - Student answer: ______
- Why is it surprising that the surface area is exactly the same as a sphere of radius `r`?
  - Student answer: ______
- What does zero Gaussian curvature allow a sheet of paper to do?
  - Student answer: ______
- Why are the straight surface rulings important?
  - Student answer: ______
- What did the wobbling center-of-mass animation help you notice?
  - Student answer: ______
- What part of the snap-fit design needs careful physical measurement?
  - Student answer: ______
- What would you redesign in version 2?
  - Student answer: ______

## Build log prompts

### 1. Mathematics and CAD generation

- Command run: `python3 cad/generate_oloid.py`
- Date and student initials only, not a full name: ______
- Radius used: ______ mm
- Full sculpture dimensions expected from the design: ______ × ______ × ______ mm
- Exact surface area formula and computed value: ______
- Exact ruling formula and computed value: ______
- Mesh volume shown in `cad/dimensions.json`: ______ mm³
- Why is mesh volume slightly different from exact volume? ______

### 2. Browser studio observations

- Did the startup self-test pass? ______
- Approximate center-height range shown by the wobble plot: ______
- What did the orange contact ruling show? ______
- What did you notice in the unrolled net that a non-developable surface could not do? ______
- Did you export the SVG net? If yes, what radius was it? ______

### 3. Real printing record

Complete this section only with real measurements after printing. Do not invent values.

- Printer model or general description: ______
- Material and color: ______
- Layer height: ______ mm
- Perimeters and infill: ______
- Whether a brim, raft, or support setting was used: ______
- Print time for one half: ______
- Print time for the pin plate: ______
- Measured socket mouth diameter after printing: ______ mm
- Measured pin stem diameter after printing: ______ mm
- Measured pin barb diameter after printing: ______ mm
- Any warping, stringing, elephant foot, bridging sag, or layer separation: ______

### 4. Real assembly and measurement record

- Did all three pins enter the first half without splitting the plastic? ______
- Did the second half align without rotation ambiguity? ______
- Did the snap engagement feel secure? Describe without exaggeration: ______
- Did you sand, ream, scale, or reprint any part? Explain exactly: ______
- How far did the assembled sculpture roll on a flat safe surface? ______
- How did the motion compare with the tangent-plane animation? ______
- One measurement proving the printed object matches or differs from CAD: ______
- One limitation of the design discovered only through physical assembly: ______

### 5. Verification record

- Command run: `python3 -m unittest`
- Number of tests run: ______
- Number of failures or errors: ______
- One exact mathematical fact the tests verified: ______
- One STL fact the tests verified: ______
- One thing the software tests cannot prove about physical plastic: ______

## Real photo placeholders

Use only real photographs taken of the actual printed object. Generated renders may be shown separately as CAD diagrams, but they must not be represented as physical-build evidence.

[INSERT REAL PHOTO 1 — FULL ASSEMBLED OLOID]

Caption prompt: What should a judge notice first about the real object? ______

[INSERT REAL PHOTO 2 — HALVES, PINS, AND SOCKETS BEFORE ASSEMBLY]

Caption prompt: Which fit or clearance detail is visible? ______

[INSERT REAL PHOTO 3 — ROLLING OR DISPLAY CRADLE TEST]

Caption prompt: What evidence of the real motion does this photo provide? ______

[INSERT REAL PHOTO 4 — PAPER NET OR NET COMPARISON]

Caption prompt: How does the flat sheet demonstrate zero Gaussian curvature? ______

## Student draft outline

Complete every blank in the student author's own words:

- Introduction: what I built and why: ______
- Mathematical construction: the two perpendicular circles explained simply: ______
- Surface-area surprise: why `A = 4πr²` matters: ______
- Developability: why the net can flatten without stretching: ______
- CAD design: how the split plane, sockets, pins, and cradle were designed: ______
- Printing: real settings, problems, and measurements: ______
- Assembly: real snap-fit evidence and alignment notes: ______
- Rolling test: comparison between physical motion and the mathematical animation: ______
- Limitations: what the CAD did not predict: ______
- Conclusion: what I learned and what I would redesign: ______

## Academic honesty notes

- Do not claim placeholder images are real photos.
- Do not use stock photos as build evidence.
- Do not use generated renders as physical-build evidence.
- Do not copy this worksheet verbatim as the final article narrative.
- Credit help from a parent, teacher, librarian, or maker mentor in the student's own words.
- Do not publish addresses, school names, full names of minors, email addresses, or other personal information.
