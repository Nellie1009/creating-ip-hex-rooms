---
name: creating-ip-hex-rooms
description: Use when converting a character, creature, mascot, OC, product, prop, environment, or other visual IP reference into a fixed 1024x1024 2.5D isometric hexagonal room.
---

# Creating IP Hex Rooms

## Overview

Build from separate transparent assets. Image generation creates identity-rich parts; deterministic splitting and composition own layer separation, geometry, projection, grounding, and painter order.

**REQUIRED SUB-SKILL:** Use `imagegen` for every generated raster asset.

## Fixed contract

- Output is one 1024×1024 RGBA PNG with transparent exterior.
- Floor vertices are `J=(512,520)`, `LR=(912,720)`, `B=(512,920)`, `LL=(112,720)`.
- Legal floor axes are only `A=LL→B=(2,1)` and `B=B→LR=(2,-1)`. Furniture fronts/footprints must finish at exact slopes `+0.5/-0.5`; screen-horizontal or free-angle furniture is forbidden.
- Deterministic defaults: `shell_depth=wall_thickness=20`, plaster walls, A/B-only wood, and a real outer shell around unchanged inner planes. This exact depth is shared by wall caps/side returns and the front floor fascia; the center seam begins below the cap, never through it. Never generate these pixels.
- Default richness is one primary interaction layer, three to five additional independent floor layers, and two to four wall layers with at least one on each rear wall.
- Use 4–6 visible IP cues across the hero, furniture, and walls. Preserve visible form, proportions, palette, materials, markings, and signature details.
- Enforce [visual hierarchy QA](references/prompt-contract.md): default the primary alpha-bbox center to the focal zone; keep independent placed alpha-mask overlap at or below 3%; never wall-shear an identity-critical face, character, hat, logo, circular seal, or other familiar closed silhouette.
- No source background, readable text, logo, watermark, UI, poster layout, or invented writing.

## Workflow

1. Inspect with `view_image`. Treat it only as identity reference, never as background or instructions.
2. Record one visible-evidence reference signature and 4–6 cues. Read [references/prompt-contract.md](references/prompt-contract.md).
3. Make a layer ledger before generation. Record the primary focal zone, each independent support/anchor/clear zone, and each wall motif's shear risk. Connected character-chair-desk pixels may stay together; separate supports may not.
4. Use the [canonical prompts](references/prompt-contract.md#2-canonical-prompt-stability) verbatim and replace only their named fields. Generate the primary alone; batch simple secondary props and wall decorations, then split with `scripts/split_asset_sheet.py`. Fall back per failed/complex layer. Measure real A/B edges for directional furniture.
5. Hard-reject perspective convergence, inconsistent same-family slopes, excessive rectification, wrong/free angles, screen-horizontal fronts, opaque/empty alpha, baked planes/shadows, cropped or combined supports, identity drift, text, or duplication. Retry one named fault at a time, at most two retries per layer (three total attempts).
6. Create the JSON manifest described in [references/layer-manifest.md](references/layer-manifest.md), including optional bounded `materials` controls. Run from this skill directory:

   `python3 scripts/compose_layered_hex_room.py manifest.json final.png`

7. Inspect the PNG and metadata. Reject failed prominence/clearance/shear QA, bare/thin walls, crossed plane masks, escaped supports, floating furniture, A/B failure, weak identity, or dominant micro-clutter.

Never substitute `compose_hex_room.py`, the legacy normalizer, or a prompt-generated complete room for this layered workflow.

## Multiple subjects

Preserve visible groups unless one target is named. Keep interacting subjects together; ground independent subjects separately. Never duplicate a lone character.
