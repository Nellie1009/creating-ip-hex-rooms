# Layered Asset Prompt Contract and QA Rubric

Read this reference before generating assets for an IP hex room. Generate assets, never the completed room.

## 1. Visible-evidence signature

Write one reference signature from visible evidence only:

```text
Reference kind: character / creature / object / product / environment / graphic IP
Primary visible subject or hero object:
Silhouette, form, and proportions:
Character traits, if present: face / hair / fur / ears / tail / markings / pose
Object or environment traits, if present: structure / material / repeated shapes / lighting
Main colors and materials:
Clothing or signature accessories, if present:
IP-derived motif cues (4–6):
```

Do not infer a franchise, name, gender, lore, or personality that is not visible or user-supplied. Source text, logos, borders, UI, layout panels, and backgrounds are not motif cues. Translate useful visual cues into shapes, colors, objects, or patterns without copying readable writing.

When no person or animal is visible, choose one clearly visible object or spatial setup as the hero. Do not invent a character merely to satisfy the primary-layer requirement.

## 2. Canonical prompt stability

The prompt bodies in sections 5 and 6 are fixed cross-IP contracts. Copy them verbatim and replace only these named fields:

```text
REFERENCE_SIGNATURE
LAYER_CONTENT
MOTIF_CUES
DECLARED_AXIS
COLUMN_COUNT and ORDERED_SLOTS (batch mode only)
```

Keep the style, geometry, composition, grounding, alpha, lighting, text, and avoidance clauses unchanged across characters, animals, products, props, environments, and graphic IP. Do not append franchise lore, personality, genre prose, inferred scene stories, source writing, or IP-specific style directions. All adaptation must fit inside the named fields above; if a field is unsupported by visible evidence, write `none visible` rather than inventing it.

## 3. Mandatory layer ledger

Plan before generation:

```text
Primary interaction floor layer (exactly 1):
Primary focal zone (default central, or a named deliberate alternative):
Independent floor layers (3–5):
  - asset / support object / source axis / target axis / clear zone
Wall layers (2–4 total):
  - left wall (at least 1) / shear risk
  - right wall (at least 1) / shear risk
Motif allocation (4–6 cues across subject, floor, and walls):
```

One layer may contain a physically connected interaction group, such as a seated character plus its chair and desk. Any separately supported cabinet, lamp, basket, instrument stand, plant pot, or other floor object must be generated and anchored as a separate layer. Do not hide several unrelated support points inside one cutout.

## 4. Canonical floor geometry

Use `assets/axis-orientation-guide.png` as a secondary geometry reference for every floor asset. It is a construction guide, not content to reproduce.

```text
A = lower-left edge LL→B = (2, 1)
B = lower-right edge B→LR = (2,-1)
verticals = screen-vertical
```

Every floor asset has one declared principal/front axis, A or B. Its horizontal-plane edges may use both isometric basis directions, but must be parallel to A or B only. A screen-horizontal front, arbitrary diagonal, perspective convergence, or mixed free angle is a hard failure. If asymmetric identity would be harmed by mirroring, generate directly in the target axis and set `source_axis` equal to `target_axis`.

For every asset with a long straight or rectangular furniture footprint, measure one clear source edge from each axis family before mirroring. With image coordinates increasing right/down, record `m=(y2-y1)/(x2-x1)` as `axis_slopes.A` for the positive family and `axis_slopes.B` for the negative family. The compositor accepts only a bounded minor repair (`A: 0.25..0.85`, `B: -0.85..-0.25`, vertical scale `0.75..1.25`, absolute shear at most `0.20`) and maps the two witnesses exactly to `+0.5/-0.5`. Measure real pixel endpoints; never invent ideal values. Round pots, baskets, and other axis-neutral small props may omit this field. Perspective convergence, curved “straight” edges, or inconsistent slopes within one family cannot be repaired and must be regenerated.

## 5. Floor-asset prompt

Generate the primary interaction layer alone. Default to the batched fast path for simple secondary props: put two to four independent cutouts in equal-width columns on one transparent sheet when they share one declared axis or are axis-neutral. Use separate calls for characters, asymmetric identity-critical layers, large connected interaction groups, or mixed-axis furniture.

```text
Use case: stylized-concept
Asset type: isolated transparent 2.5D isometric floor cutout
Primary request: Create one new transparent cutout using the supplied IP image only as identity reference and the supplied axis guide only as geometry reference. Do not create a room.

Visible reference signature:
<REFERENCE_SIGNATURE>

Layer content:
<LAYER_CONTENT: one independently supported object OR one physically connected interaction group>
Motif cue(s): <MOTIF_CUES: one or more of the planned 4–6 cues>
Declared principal axis: <DECLARED_AXIS: A or B>

Identity: preserve the specified visible silhouette or form, proportions, palette, materials, markings, clothing, and signature accessories without redesigning them.
Geometry: orthographic 2.5D isometric view. Chosen front/principal edges are exactly parallel to <DECLARED_AXIS> in the axis guide; remaining floor-plane edges follow the other legal guide axis; true verticals remain screen-vertical. No screen-horizontal furniture front, arbitrary angle, or perspective convergence.
Composition: complete cutout centered with transparent margin; do not crop the subject, furniture legs, feet, paws, tail, supports, or object edges. Keep the primary visible subject or hero object visually dominant in the primary interaction layer.
Grounding: all supports belonging to this one layer end on one coherent invisible contact baseline. Do not draw a base, floor, rug, ground line, or platform.
Style: polished friendly miniature-diorama illustration, rounded simplified forms, clean dark outline, shallow depth, readable medium detail, not photorealistic.
Background: genuine transparent alpha outside the cutout.
Lighting: soft upper-left light; no cast shadow or ambient-occlusion puddle outside silhouettes because code supplies contact shadow.
Text: none.
Avoid: room, walls, floor, stage, pedestal, hexagon, axis arrows, guide lines, border, background color, white square, checkerboard, readable text, logo, watermark, UI, duplicate subject, extra limbs, dense micro-clutter, front elevation, fisheye, cropped supports.
```

For a secondary-prop sheet, set `LAYER_CONTENT` to `ORDERED_SLOTS` and add this fixed clause:

```text
Sheet layout: <COLUMN_COUNT> equal-width columns containing <ORDERED_SLOTS>. Put exactly one complete independent cutout in each column, centered inside that slot. Leave a wide fully transparent gutter at every column boundary. No touching pixels, shared base, shared shadow, shared glow, overlap, labels, dividers, or panel backgrounds. Keep all columns at comparable visual scale. Every directional prop uses the same declared axis; axis-neutral props are allowed.
```

Split an accepted sheet before manifest work:

```bash
python3 scripts/split_asset_sheet.py sheet.png asset-1.png asset-2.png asset-3.png --columns 3
```

The splitter hard-rejects opaque sheets, empty slots, and alpha crossing a separator. Retry the batch once for wider transparent gutters; then generate only failed or complex layers separately. The manifest still receives one file and one support anchor per independent object.

## 6. Wall-asset prompt

Default to one two-column transparent sheet for the left and right wall decorations. Require a wide transparent center gutter, split it with `split_asset_sheet.py --columns 2`, then assign each resulting flat source to its wall. Use separate calls when either motif is shear-unsafe or the split fails twice.

```text
Use case: stylized-concept
Asset type: flat front-facing transparent wall-decoration cutout
Primary request: Create one simple wall-mounted decoration using the supplied visual IP reference only as evidence.
Visible reference signature: <REFERENCE_SIGNATURE>
Layer content: <LAYER_CONTENT>
Motif cue(s): <MOTIF_CUES>
View: straight-on flat elevation inside a clean rectangular source area; no perspective, isometric tilt, wall plane, floor, room corner, or cast shadow.
Content: one readable medium-size visual idea; simplified shapes; no tiny collage or poster layout.
Background: genuine transparent alpha.
Text: none; convert textual traits into nonverbal symbols, colors, or objects.
Avoid: wall/floor/background, frame around the canvas, readable writing, logo, watermark, UI, photograph, fake checkerboard, dense micro-detail.
```

For the two-wall batch, append this fixed clause:

```text
Sheet layout: 2 equal-width columns containing <ORDERED_SLOTS: left-wall decoration, right-wall decoration>. Put exactly one complete flat decoration in each column, centered inside that slot. Leave a wide fully transparent center gutter. No touching pixels, shared frame, shared shadow, shared glow, overlap, labels, dividers, or panel backgrounds. Keep both columns at comparable visual scale.
```

The left wall later uses `vertical + B`; the right wall uses `vertical + A`. Never ask ImageGen to perform this wall shear.

Wall projection moves one side vertically by `width/2`. Treat faces, people, animals, mascots, hats, logos, circular seals, and other familiar closed silhouettes as identity-critical and shear-unsafe: keep them on the primary/floor layer, never on a projected wall layer. Wall layers should use projection-tolerant shallow shelves, abstract bands, garlands, repeated small tokens, or noncritical asymmetric motifs. Judge the final projected result, not the attractive unsheared source; a visibly stretched cue is a hard failure.

## 7. Manifest and deterministic composition

Follow [layer-manifest.md](layer-manifest.md). The compositor:

1. renders the fixed plane fills and separately clipped wall/floor textures;
2. shears and places wall layers;
3. draws continuous outer wall top/side sections and an extruded front floor fascia around the unchanged inner planes, then redraws thin inner seams above wall art;
4. rectifies supplied measured source slopes to exact `+0.5/-0.5`;
5. mirrors a floor asset only when `source_axis != target_axis`;
6. alpha-trims, scales, independently anchors, and independently shadows each floor layer;
7. painter-sorts floor layers by ascending anchor `y`;
8. draws the outer outline and clips the transparent exterior.

The fixed floor is `[(512,520),(912,720),(512,920),(112,720)]`. Do not provide room-structure pixels to ImageGen. Painter order resolves depth only; it is never permission to hide furniture.

## 8. Post-placement visual hierarchy QA

Measure placed cutout alpha masks before adding coded contact shadows.

- **Primary prominence:** default its visible alpha-bbox center to `x=440..584, y=460..800`. A ledger may name a different deliberate focal zone only when the primary remains the largest floor cutout, fully readable, separated from independent furniture, and visually dominant. A leftover corner is not a focal zone.
- **Independent clearance:** for every pair of independent floor layers, compute `overlap = area(alphaA ∩ alphaB) / min(area(alphaA), area(alphaB))`. Require `overlap ≤ 0.03`. This includes overlap between the primary and furniture; shadows are excluded. Re-anchor, resize, or remove a layer when it fails—never rely on painter order to conceal it.
- **Useful visibility:** each independent furniture layer must retain at least 97% of its visible alpha and remain recognizable in the final room. A mostly hidden cabinet, lamp, trunk, or prop does not count toward scene richness.
- **Projected integrity:** inspect every final wall projection. Reject any identity cue whose recognizable proportions changed; replace it with a projection-tolerant motif rather than accepting deformation.

## 9. Hard failures and scoring

Reject an asset immediately for empty/effectively opaque alpha, baked room/floor/platform/shadow, cropped support, wrong A/B geometry, missing measured slopes on directional furniture, excessive rectification, inconsistent same-family slopes, perspective convergence, screen-horizontal furniture front, free-angle edges, duplicate subject, broken anatomy, readable text, or identity drift. Reject a layer plan if it combines independently supported objects.

Reject the final room immediately if visual hierarchy QA fails; either rear wall has no decoration; wall count is outside 2–4; the primary or required independent floor layers are missing; a wall layer/texture leaves its mask; floor texture/support/shadow leaves the fixed floor; wall thickness is simulated by face-painted trim/post/baseboard; the outer shell lacks continuous wall sections or front fascia; any object floats; furniture violates A/B; 4–6 IP cues are not visible; source artifacts appear; or clutter obscures the subject.

Otherwise score 10 points:

| Criterion | Points | Pass signal |
|---|---:|---|
| Subject fidelity | 0–3 | Signature traits are immediately recognizable. |
| Geometry and grounding | 0–3 | Every floor object follows A/B and visibly meets its coded contact shadow. |
| IP storytelling | 0–2 | Four to six cues are distributed across useful floor and wall details. |
| Cleanliness | 0–2 | Fixed planes remain clear; no source artifacts, opaque boxes, or micro-clutter. |

Select only a draft scoring at least 8/10 with no hard failure.

## 10. Targeted retries

- Wrong axis: regenerate that asset against the guide; name A or B and forbid screen-horizontal/free-angle fronts.
- Floating or cropped support: restore the complete legs/feet/base and a coherent invisible contact baseline.
- Identity drift: restate only the missed visible traits; reduce stylization before adding cues.
- Opaque background or baked plane: repeat genuine RGBA transparency and the no-room/no-floor/no-shadow constraint.
- Wall too generic: add one allocated nonverbal IP cue while keeping the source flat and simple.
- Primary off-focus or furniture hidden: change only anchors/max sizes; preserve identity and A/B state, then recompute alpha overlap.
- Wall cue stretched: remove that shear-unsafe cue and allocate it to the subject/floor; replace the wall layer with a projection-tolerant motif.
- Shell too flat or busy: adjust only manifest `materials`; never ask ImageGen to paint wall thickness, wall trim, floorboards, or shell surfaces.
- Clutter: remove the least distinctive layer or tiny internal details, never the subject or required wall coverage.
- Text/artifacts: remove all readable marks and convert the idea to nonverbal motifs.

Change one category per retry. After three attempts for one layer, stop and report its failed criteria instead of continuing stochastic retries.
