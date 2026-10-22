# Tract Lab: browser experiment workspace

Tract Lab selects and compares **existing** streamlines. It does not generate new pathways, segment MRI, register images or identify named anatomical bundles automatically. Those heavy workflows retain their cluster-only execution guards.

## Install and start

Use Python 3.11 and a dedicated environment; never install into FSL or combine the app extra with the existing `tracking` extra. FURY 2 needs NumPy 2; the preserved tracking environment requires NumPy below 2.

```sh
python3.11 -m venv .venv-app
source .venv-app/bin/activate
python -m pip install -e '.[app,app-test]'
python -m pip install -r requirements-app.lock.txt
python scripts/capstone app
```

Open `http://127.0.0.1:8765` in your browser. An alternative port can be supplied with `app --port 8766`. In this prepared checkout you can also launch directly with `.venv-app/bin/python scripts/capstone app`. The server does not automatically open a browser. Stop it with Ctrl+C. The lock records the tested macOS/Apple Silicon/Python 3.11 package set; other platforms may need a separately tested resolution. No application bundle is included.

Data stays on this machine. The service binds only to loopback, refuses foreign origins, and requires a session token for changes. It is a single-user local service, not a network deployment. FURY renders offscreen; no desktop viewer is launched. Do not use port forwarding or expose the service publicly.

## First experiment

1. Put tractograms, reference images, masks and atlases inside ignored `inputs/`. Existing supplied data is already under `inputs/Mono20221220_Dec_78dir/`. Use Browse to navigate the configured roots, or enter an input path.
2. Name the experiment and choose an uncompressed TRK/TCK tractogram and a **3D** NIfTI reference in its anatomical space. Give the space a subject-specific name and confirm alignment. Matching dimensions alone cannot establish alignment.
3. Add named regions. Binary masks must contain 0/1. Atlas regions use positive integer labels separated by commas. Multiple labels form one region. Probability maps need an explicit threshold in [0,1].
4. Atlas inputs also appear as individual labels in the Region A/B dropdowns, not only whole-hemisphere groups. Optional `label_names` metadata supplies display names; Mono demo names follow the unverified notebook ordering. Selected labels become separate single-label masks, including when both are from the same hemisphere; saving and reloading preserves those choices. Choose a region pair and its relationship: endpoints in A/B (either stored direction) or passage through both. Additional required regions must all be crossed; touching any excluded region rejects a route. All enabled rules combine with AND.
5. Optionally limit physical length or tortuosity. Tortuosity is length divided by straight-line endpoint distance; closed routes have undefined tortuosity and fail enabled tortuosity filters.
6. Validate, then Preview sample. The default oblique **3D view** shows a transparent brain outline when an optional **Brain surface mask** is supplied. Use a binary brain mask matching the reference grid and affine; the app does not extract a brain from MRI intensities. Coloured regions appear as separate 3D surfaces. Under the preview, adjust **Brain opacity**, **b0 opacity**, and each named **mask opacity** independently; zero hides that layer. Checkboxes toggle the brain, masks and b0 slice planes separately. Top/Front/Side are RAS world-axis camera presets, not a claim of subject ACPC alignment. Tracts use local orientation colours in world space: red = left–right, green = front–back, blue = up–down, with blended colours for mixed orientations. Colours do not indicate signal flow or tissue class, and do not modify TRK exports. Camera buttons, slice sliders, opacity and line width regenerate an image after the control is released; no continuous 3D animation is included.
7. Run experiment to process the source in bounded memory. Completed selections automatically display a preview of the saved selected TRK; camera changes retain that result. Empty results clear the previous tract image and explicitly report zero matches. Every run card shows retained/examined counts; View result reopens a saved result without rerunning filtering. The original files and selected geometry remain unchanged. Cancel is available during processing; interrupted output is not advertised as complete.
8. Save recipe stores an ignored JSON recipe in `inputs/recipes/`. Load recipe can reopen it without a terminal. Complete runs also provide a recipe snapshot and downloadable results. Recipe paths are absolute in app snapshots; when moving to another machine, update them or use relative paths in JSON, resolved from the recipe file's directory.

The preview uses a reproducible reservoir sample of up to 2,000 source streamlines (seed 0). A sparse selection may show no routes even when a full run finds matches. Changing rules does not automatically rerun processing. At most 200,000 points are rendered, in a 960×720 image; display simplification does not alter exported data.

Surfaces use display-only voxel pooling to at most 80 cells per axis, retaining any foreground in each block. They can look blocky and overestimate small boundaries; inspect the MRI slices and original masks for detailed alignment. This is a lightweight surface view, without volume ray casting. Default mask opacity is 5% for context regions and 55% for individual labels chosen in the pair dropdowns. Brain opacity starts at 20%. View and opacity settings save in `preview.camera`; the optional `brain_mask` path resolves relative to the recipe directory. These settings do not affect scientific selection, density or exported geometry. Camera/opacity changes reuse the source sample and keep a displayed saved selection selected.

Loaded inputs and region definitions collapse into labelled rows; expand them to edit paths, labels or additional rules. Active length/tortuosity filters open on recipe load. The header links jump between Experiment, Preview and Results. Secondary artifacts and run IDs are under **Files and run ID**, while **Download TRK** stays visible. See [interface design notes](UI_DESIGN.md) for the design rationale.

## Results and comparisons

Each unique run lives under ignored `outputs/experiments/`. A completed selection provides `selected.trk`, little-endian uint64 zero-based source IDs, `recipe.json`, `summary.json`, `summary.csv`, `result.json`, source SHA256 fingerprints, software versions, status and logs. The snapshot records the assigned output directory. Cancelled/failed runs retain diagnostics but do not serve incomplete scientific outputs.

Summary reports counts and bounded-memory distributions, with exact count/min/max/mean. Histograms use 50 bins over 0–500 mm for length and 0–10 for tortuosity, with explicit overflow counts. Undefined tortuosity is excluded from that distribution.

Occupancy is retained for comparisons. Optional density images count **each streamline once per visited voxel**; normalized density divides by retained streamline count. These are reconstruction summaries, not fibre counts or connection strength.

Choose two completed selections to compare. Matching source SHA256 permits exact ID intersection/unique counts and Jaccard overlap. Different source files are compared spatially, without inventing individual correspondences. Both require matching grids and the same declared anatomical space. Empty-vs-empty overlap is reported as undefined, not perfect agreement. Do not compare different subjects without externally reviewed registration.

Download TRK exports the selection for DSI Studio. Show in Finder reveals the completed output on macOS, only when explicitly clicked. Open the exported tractogram in your existing DSI Studio session with its matching reference; verify anatomical alignment. The app never launches DSI Studio automatically.

## Limits and safety

One worker handles processing or rendering at a time. The backend supervises combined Python backend/worker RSS with a 2 GiB budget and can terminate an over-budget worker. This is **not** a hard operating-system limit and excludes browser/GPU allocations. Keep other large applications closed; full-subject performance and peak memory have not been measured. References are limited to 16 million voxels and recipes to 16 regions. Large inputs may need cluster execution even though manipulation is allowed locally.

Masks/atlases must share the reference grid and affine. No registration, resampling, affine copying or filename-based correction is performed. Invalid/out-of-bounds streamlines are counted and skipped; entirely invalid sources fail. Segment traversal detects region crossings between stored points, with half-open voxel cells around integer centres.

## CLI and tests

```sh
python scripts/capstone tractography select --recipe inputs/recipes/EXPERIMENT.json
python scripts/capstone tractography select --recipe inputs/recipes/EXPERIMENT.json --execute
python scripts/capstone tractography compare --run-a outputs/experiments/RUN_A --run-b outputs/experiments/RUN_B --execute
python -m unittest discover -s tests -v
```

Existing individual select flags remain available. They require `--space 'SUBJECT diffusion' --confirm-alignment`; atlas pairs need both IDs. Optional `--output outputs/selection/result.trk` creates an additional export and must not overwrite an existing file. CLI commands default to plans and do not import FURY merely to print help.

Tests use tiny synthetic fixtures and no supplied MRI analysis. Browser acceptance testing uses the in-app browser DOM controls, never computer mode. For an optional synthetic browser demo:

```sh
python -c "import sys; sys.path.insert(0, 'tests'); from app_fixtures import fixture; fixture('inputs/synthetic-app-test')"
```

Then Load recipe → inputs → synthetic-app-test → recipe.json. Expected endpoints: 2 of 4 routes; passage: 3 of 4. This example is deliberately artificial and cannot validate macaque anatomy.

## Real-data smoke test

A bounded real-data test used a reproducible 200-streamline reservoir sample from Mono's supplied 335,281-route tractogram, with the actual b0 image and supplied warped WM/GM masks. MRI and masks were cropped without interpolation to remove empty background and reduce display memory. Requiring WM passage and length ≥20 mm retained 86 of 200 routes, with no invalid routes. This is a subset demonstration, not a full-subject benchmark or anatomical validation. Local recipe, source-ID mapping and evidence are in ignored `outputs/real-brain-demo/`.

The 3D smoke test reopened the saved five-route cortical-pair result in the in-app browser, changed brain and individual-label opacities, and saved/reloaded those settings. Its brain outline uses a display union of the supplied warped WM, GM and CSF masks with the same crop. This is existing tissue-mask context, not a new segmentation or independently validated brain extraction. Mask provenance is recorded in `outputs/real-brain-demo/brain_surface_provenance.json`.

The real-data test exposed two FURY 2.0 display issues: an extra translation on line actors and slice-plane equations being interpreted in world coordinates. The preview adapter now preserves world-space line positions and transforms slice-plane equations explicitly. Regression tests cover translated/reflected image geometry; scientific selection and export coordinates are unaffected by these display fixes.
