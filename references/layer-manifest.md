# Layer Manifest Reference

`scripts/compose_layered_hex_room.py` consumes one JSON manifest and produces the fixed 1024×1024 RGBA room. Store generated assets beside the manifest or use explicit paths. Relative asset paths resolve from the manifest directory, not the current shell directory.

## Required scene budget

Before running the compositor, hard-fail the workflow unless the manifest represents:

- exactly one primary subject interaction floor layer;
- three to five additional independently supported floor layers;
- two to four wall layers total, with at least one assigned to `left` and one to `right`;
- four to six visible IP-derived motif cues distributed across subject, floor furniture, and wall decoration.

The compositor mechanically enforces 2–4 wall layers, both wall sides, and 4–6 total floor layers. The manifest does not label which floor layer is primary or enumerate semantic cues, so the layer ledger and visual QA enforce those semantic facts. Paths, known fields, legal axes, placements, alpha, and plane containment are also strict; unknown or misspelled fields are rejected.

## Complete example

```json
{
  "palette": {
    "left_wall": "#FFF2AE",
    "right_wall": "#DDF3C8",
    "floor": "#E6C58D",
    "outline": "#312A20",
    "seam": "#695941"
  },
  "materials": {
    "wall_thickness": 20,
    "wall_texture": "plaster",
    "floor_texture": "wood",
    "texture_strength": 30
  },
  "wall_layers": [
    {
      "path": "assets/bear-frame.png",
      "wall": "left",
      "top_left": [170, 390],
      "width": 140,
      "height": 100
    },
    {
      "path": "assets/duck-pegboard.png",
      "wall": "right",
      "top_left": [650, 300],
      "width": 140,
      "height": 100
    }
  ],
  "floor_layers": [
    {
      "path": "assets/subject-at-desk.png",
      "anchor": [520, 820],
      "max_size": [430, 470],
      "source_axis": "A",
      "target_axis": "A",
      "axis_slopes": {"A": 0.60, "B": -0.57}
    },
    {
      "path": "assets/book-cabinet.png",
      "anchor": [300, 690],
      "max_size": [220, 280],
      "source_axis": "B",
      "target_axis": "B",
      "axis_slopes": {"A": 0.53, "B": -0.48}
    },
    {
      "path": "assets/guitar-stand.png",
      "anchor": [285, 790],
      "max_size": [150, 230],
      "source_axis": "A",
      "target_axis": "A",
      "axis_slopes": {"A": 0.51, "B": -0.49}
    },
    {
      "path": "assets/duck-lamp-cabinet.png",
      "anchor": [745, 690],
      "max_size": [210, 270],
      "source_axis": "A",
      "target_axis": "A",
      "axis_slopes": {"A": 0.49, "B": -0.52}
    }
  ]
}
```

This example has one primary interaction plus three additional floor layers. Add at most two more independent floor layers when the scene needs them.

## Palette

`palette` is optional. Omitted keys use the compositor defaults. The only accepted keys are:

| Key | Plane or stroke |
|---|---|
| `left_wall` | Left rear wall fill |
| `right_wall` | Right rear wall fill |
| `floor` | Fixed floor-rhombus fill |
| `outline` | Outer room outline |
| `seam` | Wall junction and wall/floor seams |

Values are fully opaque Pillow-compatible color strings such as `#FFF2AE`. Invalid or transparent colors and unknown keys are rejected.

## Materials

`materials` is optional. Omitted keys use the deterministic defaults shown above. Unknown keys and out-of-range values are rejected.

| Key | Accepted values | Effect |
|---|---|---|
| `wall_thickness` | Integer `0..32`; default `20` | The single `shell_depth` for the six-sided outer shell: wall top sections, vertical side returns, and the front floor fascia use this same actual depth. Odd output-pixel values round outward by one pixel so every diagonal shell edge remains exactly 2:1. The center seam starts inside the inner room, below the top cap. It never paints a baseboard or thick corner post onto a wall face. `0` is diagnostic only and fails the skill's thick-wall delivery contract. |
| `wall_texture` | `plaster` or `none` | Low-contrast deterministic marks clipped independently to the left and right walls. |
| `floor_texture` | `wood` or `none` | Sparse plank seams using only exact A/B slopes and clipped to the floor. |
| `texture_strength` | Integer `0..64`; default `30` | Alpha strength for both material textures; `0` disables texture marks. |

These controls never move the fixed inner floor, inner wall masks, anchors, or A/B axes. `wall_thickness` changes only the surrounding outer shell; texture controls change appearance only. Keep texture subordinate to the IP and use wall layers—not material noise—for identity cues.

## Wall layer fields

| Field | Meaning |
|---|---|
| `path` | Existing transparent flat front-facing asset. |
| `wall` | Exactly `left` or `right`. |
| `top_left` | Two integer output coordinates `[x,y]` for the first projected quad corner. |
| `width` | Positive even integer source width after resizing. Evenness preserves the exact half-slope. |
| `height` | Positive integer source height before shear. |

Projection is deterministic:

```text
left:  (x,y) → (x+w,y-w/2) → (x+w,y+h-w/2) → (x,y+h)
right: (x,y) → (x+w,y+w/2) → (x+w,y+h+w/2) → (x,y+h)
```

Thus a flat source horizontal becomes slope `-0.5` on the left wall or `+0.5` on the right wall, while source verticals remain screen-vertical. A quad that leaves its selected wall plane is rejected; do not rely on clipping to rescue bad placement.

## Floor layer fields

| Field | Meaning |
|---|---|
| `path` | Existing transparent cutout containing one support object or one connected interaction group. |
| `anchor` | Two integer output coordinates `[x,y]`; the compositor places the cutout's lowest support-band center here. It must lie inside the fixed floor. |
| `max_size` | Positive integer `[width,height]` bounding box used for aspect-preserving fit; neither dimension may exceed the fixed 1024px canvas. |
| `source_axis` | The asset's visually verified principal axis: only `A` or `B`. |
| `target_axis` | Desired room principal axis: only `A` or `B`. |
| `axis_slopes` | Required for long straight/rectangular furniture: measured source slopes `{"A": positive, "B": negative}`. Omit only for genuinely round or axis-neutral small props. |

The axes are exact discrete states:

```text
A = (2, 1)   parallel to LL→B
B = (2,-1)   parallel to B→LR
```

Measure each slope from real source-image endpoints before mirroring, with image coordinates increasing right/down: `m=(y2-y1)/(x2-x1)`. The compositor solves `y'=c*x+d*y+t`, where `d=1/(mA-mB)` and `c=0.5-d*mA`, so the two measured families become exactly `+0.5/-0.5` while true verticals stay vertical. It accepts only `A: 0.25..0.85`, `B: -0.85..-0.25`, `d: 0.75..1.25`, and `|c|≤0.20`; stronger correction must be regenerated. This bounded transform cannot repair perspective convergence or inconsistent slopes within one family.

Rectification runs before orientation. If `source_axis == target_axis`, rectified pixels keep their side. If they differ, the compositor mirrors horizontally, swapping the exact A/B families. No rotation or free-angle state exists. Never mislabel an arbitrary-angle asset or invent ideal `axis_slopes`; use real pixel measurements. For side-specific asymmetric identity, generate directly in the target axis and keep the two axis labels equal.

Give every independently supported floor object its own manifest entry. Painter order is a stable ascending sort by `anchor.y`, so farther objects use smaller anchor `y`, nearer objects use larger anchor `y`, and equal-depth layers keep manifest order.

Painter order is not a layout tool. Before delivery, reconstruct each placed cutout's alpha mask without its coded shadow. The primary uses the focal zone recorded in the layer ledger (default bbox center `x=440..584, y=460..800`). For every independent pair, require `area(alphaA ∩ alphaB) / min(area(alphaA), area(alphaB)) ≤ 0.03`; each furniture layer must retain at least 97% visible alpha. Re-anchor or resize failed layers rather than hiding them behind nearer layers.

## Run and inspect

From the skill directory:

```bash
python3 scripts/compose_layered_hex_room.py /absolute/path/manifest.json /absolute/path/final.png
```

The command prints JSON metadata. For each wall layer, `alpha_outside_wall` must be `null`; for each floor layer, `support_outside_floor` must be `null`. Confirm focal-zone/overlap/visibility QA, textures stay on their planes, floor seams use A/B only, the top cap is unbroken by the center seam, and wall/floor shell depth matches. Inspect projected wall art after shear: identity-critical faces, characters, animals, hats, logos, circular seals, and familiar closed silhouettes are forbidden because projection can visibly deform them. Output must be 1024×1024 RGBA with transparent corners.

Treat any parser/compositor exception as a hard failure. Also hard-fail delivery for a bare rear wall, the wrong layer budget, combined independent supports, floating furniture, screen-horizontal or free-angle furniture, weak subject identity, fewer than four or more than six cues, readable text, or excessive micro-clutter—even when the script can render the pixels.
