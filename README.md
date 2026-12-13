# Woodfield Mall — 3D Blockout

A game-ready 3D blockout of **Woodfield Mall** (Schaumburg, IL) — the largest
mall in the Midwest — built entirely from vector floor-plan data, with a
walkability audit, vertical circulation, and a self-contained WebGL viewer.

![Top view](renders/render_top.png)

![Exterior](renders/render_shell.png)

## View it

**Live: [woodfield-mall-3d.vercel.app](https://woodfield-mall-3d.vercel.app)**

Or open **[`viewer/woodfield_viewer.html`](viewer/woodfield_viewer.html)** in any
modern browser. It's fully self-contained (three.js + the model are inlined —
no server, no network needed):

- drag to orbit, scroll to zoom, right-drag to pan
- toggle each level and the building shell (facade + roof)
- **explode slider** to pull the three levels apart
- top-view / reset buttons

![Food court](renders/render_foodcourt.png)

## What's in the model

| | |
|---|---|
| Levels | 3 (lower, intermediate, upper), 4.5 m floor-to-floor |
| Envelope | ~640 × 640 m footprint, ~2.3 M sq ft GLA (Wikipedia) |
| Suites | ~240 mapped tenant spaces, color-coded by source fill |
| Vertical circulation | 7 escalator + stair banks, 7 stair cores, 2 elevator shafts — placed at the amenity-marker positions from the source floor plans |
| Shell | perimeter facade with 29 entrance portals, roof slab, 208 support columns |
| Walkability | **0 unreachable suites, 0 missing storefront frontages** on all three levels (verified by corridor-network flood fill from every entrance) |
| Geometry | 90.8 k triangles |

![Exploded](renders/render_exploded.png)

## Repository layout

```
viewer/    woodfield_viewer.html   — self-contained WebGL viewer (start here)
model/     woodfield_blockout.blend, woodfield.glb, woodfield_normalized.json
data/      source SVG floor plans + previews, directory map, game_ready.json
renders/   preview renders
scripts/   the full generation pipeline (see below) + vendor three.js
```

## Pipeline

The model is generated, not hand-modeled. Run against Blender 4.x/5.x
(the `05+` scripts execute inside Blender via its Python console or MCP):

| # | Script | What it does |
|---|--------|--------------|
| 1 | `01_normalize_svg.py` | Parses the source SVGs: applies nested transforms, flattens Bézier/arc path data to polylines, tags shapes by tenant group id |
| 2 | `02_align_scale.py` | Filters deco/outlier layers, aligns the three levels with an Umeyama similarity transform on shared anchor centroids (Macy's / JCPenney / Nordstrom / Primark — residuals < 1.5% of anchor spread), scales to meters, dedupes fill/stroke-ring duplicates → `woodfield_normalized.json` |
| 3 | `03_corridor_slabs.py` | *(superseded by 4 — kept for history)* first attempt at floor plates |
| 4 | `04_walkability.py` | Builds per-level suite/plate masks, runs the walkability audit (corridor connectivity, suite frontage, entrance detection), and emits facade segments, roof rectangles, and the column grid → `game_ready.json` |
| 5 | `05_build_blender.py` | Blender: wall curves, colored floor pads, amenity markers, level stacking |
| 6 | `06_add_circulation.py` | Blender: escalator banks, stair flights, elevator shafts at the 8 circulation cores |
| 7 | `07_add_slabs.py` | Blender: continuous per-level floor plates |
| 8 | `08_add_core_pads.py` | *(legacy — no longer needed after the plate fixes)* |
| 9 | `09_add_game_shell.py` | Blender: facade with entrance gaps, roof, support columns |
| 10 | `10_assemble_viewer.py` | Inlines three.js + the exported GLB into the standalone viewer HTML |

Scripts contain the original absolute paths from the working machine; adjust
the path constants at the top if you re-run them elsewhere.

## Data sources & method

- **Floor-plan vectors**: [mallwing.com](https://mallwing.com/map/woodfield-mall/)
  SVG plans (May 2026) — tenant names are encoded in the SVG group ids.
  Source data © mallwing.com; used here for personal/educational purposes.
- **Official interactive map**: [simon.com/mall/woodfield-mall/map](https://www.simon.com/mall/woodfield-mall/map/)
  (its indoor vector data is partner-gated, so the mallwing SVGs were used).
- **Location/footprint cross-check**: OpenStreetMap relation 22074825
  (763 × 647 m property incl. parking); coordinates 42.04635, -88.03769.
- **Level alignment**: the three SVGs use different unit scales; they are
  registered to each other by least-squares similarity fit on shared anchor
  store centroids. Macy's measures ~150 × 118 m on every level — a good
  consistency check.

## Assumptions & known limitations

- **Scale**: no surveyed building dimension is published, so the long axis is
  assumed to be 640 m (between the GLA-derived estimate and the OSM property
  boundary). One constant rescales everything.
- **Intermediate level**: the source only mapped its anchors; the level uses
  the upper-level footprint as a proxy plate (it is a real floor of the
  building).
- **Dining court**: the NW-wing food-court aisle opens onto an unmapped void;
  it is explicitly padded so the restaurants are reachable.
- **`Dining_Pavilion` polygon** in the source is a region label, not a suite —
  excluded from walls (it would otherwise ring the food court with a wall).
- Suite walls have **no door openings** yet (suites are solid blocks; the
  source data has no interiors) — you can walk up to every storefront.
- Not georeferenced; orientation is the source plans' (assumed north-up).

## Renders

All renders are EEVEE clay pass from the blockout scene
(`renders/`: top, shell exterior, food court interior, exploded levels,
aerial, circulation core, corridor).