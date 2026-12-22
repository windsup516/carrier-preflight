# FeatherS3 carrier preflight

**Can you find the 22 µF capacitor in the assembly package?** Searching the parts list for "22uF" misses it. On the [July 2026 reference board](https://github.com/JanM321/esphome-lg-controller/tree/71cb66696b89388d2f4004bbc5699a8d81c16983/hardware-FeatherS3), search for **C3** or **C6119899** instead. The KiCad board marking is Rev.20260717.

![C3 highlighted on a map of the exported top pads. The schematic value is 22uF, while the assembly files show the footprint name.](reference.svg)

| What to check | Observation on the pinned export |
| --- | --- |
| Schematic | C3 is 22uF. The specified ordering code is C6119899. |
| BOM | C3 is present once. Its comment is the package name, not a capacitance. |
| Placement (CPL) | C3 is on top at X 98.700, Y −54.400 mm, the midpoint of the two copper flashes. |
| Top copper | C3 pad 1 is labelled +3V3 and pad 2 GND. The controller header J2 uses pin 5 for RXD and pin 6 for TXD. |
| Parts cross-check | 14 BOM rows expand to 16 distinct placements. The PCB has all 16 ordering codes. Fourteen of those codes also appear in the schematic. |
| Fabrication files | Four copper layers, two masks, two legends, an outline, plated and non-plated drill files. |

These observations apply to the **existing design**, not to any already-manufactured units. They do not establish which component a supplier actually fits. Before ordering, compare the selected part's value, rating and package with the source and inspect the assembly preview.

## Reproduce offline

Download [this exact upstream snapshot](https://github.com/JanM321/esphome-lg-controller/archive/71cb66696b89388d2f4004bbc5699a8d81c16983.zip). Unzip it and put its project folder beside this repository. From this directory with Python 3.10 or newer:

```sh
board=../esphome-lg-controller-71cb66696b89388d2f4004bbc5699a8d81c16983
python3 -B preflight.py "$board"
python3 -B test_preflight.py "$board"
python3 -B card.py "$board" > my-reference.svg
```

No install, network request, extraction of Gerbers or board-house upload is performed by these scripts. A flat folder containing just the five named files in [reference.json](reference.json) also works. Preserve their exact bytes, including CSV line endings. The reference fingerprints are pinned to the snapshot, not fetched from the network.

Compare with the [sample output](example.json). A reference match exits 0; a detected mismatch exits 2. The six test methods check the original export and 27 altered inputs, including a missing BOM line, a missing placement, an incorrect order code, a 1 mm coordinate shift, an altered pad net and a missing internal layer.

## What changes for a damper board?

The reference files **do not** include any relays or extra sensor connectors. Do not order them expecting those additions. For a new revision, the following would go into the acceptance checklist:

- Keep the controller UART reserved. Check two addressed 3-wire probes and the spare GPIO connections against the actual FeatherS3 variant, boot state and enclosure.
- Choose the three changeover relays from the actuator's **inductive load and inrush** requirements, not just a printed resistive current rating. Check the power budget for all coils at once; do not assume the HVAC signal connector has power to spare.
- Confirm the actuator's required de-energized position and mechanical clearances. Review the schematic and layout, run ERC/DRC, generate fresh fabrication and assembly exports together and verify placement orientation and any unpopulated parts. Test one assembled prototype before duplicating it.

This is a narrow, independent reference check. It is not a general KiCad parser, a design-rule check, a new PCB, a purchase recommendation or a hardware test. The export reader expects the exact KiCad 9 formatting and X2 attributes of the linked revision. The reference drawing is a position diagram, not a manufacturing layer.

Original scripts and documentation prepared with OpenAI Codex. The referenced board is by the upstream project; no affiliation or endorsement is implied.
