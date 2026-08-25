# Creating IP Hex Rooms

A Codex skill for turning a character, creature, mascot, product, prop, environment, or other visual IP reference into a fixed 1024×1024 transparent 2.5D hexagonal room.

It separates image generation from deterministic layout: the compositor fixes the room footprint, legal A/B furniture axes, wall projection, physical shell depth, floor grounding, and layer clearance.

## Example: 焦虑猫

The following generated room uses 焦虑猫 as a visual reference. The character remains central and readable; the room distributes its green, yellow, gardening, duck, and anxious-expression cues between the subject, furniture, and wall details.

![焦虑猫 2.5D 六边形房间示意图](docs/examples/anxious-cat-room.png)

## Guarantees

- Fixed 1024×1024 RGBA room with transparent exterior.
- Furniture uses only the two legal isometric floor axes.
- Separate floor objects are independently grounded and limited to 3% alpha overlap.
- Both rear walls receive projection-safe decoration.
- A shared shell depth controls wall caps, side returns, and the front floor fascia.
- The center seam begins inside the room and never crosses the top cap.

## Contents

- `SKILL.md` — operating contract and workflow.
- `references/` — prompt, layer-manifest, geometry, and QA requirements.
- `scripts/` — deterministic compositor, material renderer, and batched-asset splitter.
- `assets/` — the fixed A/B orientation guide and room structure references.
- `tests/` — regression tests for geometry, assets, shell depth, and composition.

## Validation

```bash
cd creating-ip-hex-rooms
python3 -m unittest discover -s tests -p 'test_*.py'
```

