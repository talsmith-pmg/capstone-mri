"""Preserved historical report generator with migrated path references."""

def main():
    from pathlib import Path
    import re
    from capstone_mri.paths import project_root, outputs_dir
    import os
    ROOT=project_root()
    OUT=Path(os.environ.get('CAPSTONE_INSPECTION_OUTPUT', outputs_dir() / 'provenance'))
    OUT.mkdir(parents=True, exist_ok=True)
    text=r'''# Mono tissue mask provenance and reproduction plan
    
    Investigation date: 20 October 2026. Project root: `__ROOT__`.
    
    **No available project code creates the supplied `T1_acpc_gm_mask_warped`, `T1_acpc_wm_mask_warped` or `T1_acpc_csf_mask_warped` images.** Their segmentation procedure and the commands that moved them into diffusion space are missing from this project. Existing images and transforms support a partial reconstruction, but do not establish the original segmentation software, atlas, labels, thresholds or manual edits. Exact regeneration cannot currently be promised.
    
    The practical next step is to recover Mono's structural intermediate and native tissue maps, reproduce their resampling using the saved transforms, and then reproduce segmentation. A separately documented macaque segmentation workflow is an alternative if those materials cannot be recovered. It would produce a new baseline.
    
    ## What the tissue masks do
    
    A brain mask distinguishes brain from surrounding head tissue. Tissue segmentation separates the brain into white matter (WM), grey matter (GM) and cerebrospinal fluid (CSF). Registration aligns images from different acquisitions. Resampling writes an aligned image onto another image's voxel grid. These are separate operations: neither loading a mask nor having a registration transform tells us how tissue classification was performed.
    
    A binary mask contains only 0 and 1. A partial-volume estimate (PVE) expresses how much of a voxel is occupied by a tissue. A probability map expresses classification uncertainty; it is related to, but not identical to, a PVE. The supplied maps are binary. The original notebook passes them to DIPY's `CmcStoppingCriterion.from_pve`, whose documented inputs are tissue partial-volume maps. Preserve these inputs for reproducing the supplied baseline, and ask Dr. Shmuel whether binary maps were intentional before designing a new segmentation branch. [DIPY CMC documentation](https://docs.dipy.org/1.10.0/reference/dipy.tracking.html#dipy.tracking.stopping_criterion.CmcStoppingCriterion).
    
    ## Code evidence
    
    Notebook cell numbers below count every cell from 1, including Markdown cells; zero-based indices are also provided. Execution counts are saved notebook state, not a complete execution log.
    
    | Source | Specific evidence | What it establishes |
    | --- | --- | --- |
    | [[legacy/supplied/Rumba_macaque_78dir.ipynb|Original notebook]] cells 2–3, indices 1–2 | Hard-coded `/home/finch/projects/def-amirs/macaque/Mono_Dec_78dir`; loads DWI, gradients and `T1_to_DWI_transform/outputWarped.nii.gz`. | Uses an already aligned structural image. No registration command. |
    | Original notebook cell 4, index 3 | Constructs the three `T1_acpc_*_mask_warped.nii.gz` paths, calls `load_nifti_data`, and seeds from WM with `density=2`. | Loads supplied masks; does not create them. |
    | Original notebook cells 5–6, indices 4–5 | `odf_generated=1`; saved output says `Generated, Loading odf`. The alternative branch fits `RumbaSDModel` with `mask=white_matter`, then saves `f_wm`, `f_gm`, `f_csf` and other model outputs. | The RUMBA fractions are downstream diffusion-model outputs. WM already exists before fitting; this is not the missing structural segmentation. |
    | Original notebook cell 8, index 7 | Uses the loaded WM/GM/CSF in CMC; saved output says `Streamline not exist, Generating`. | Tissue-guided tracking, not segmentation. |
    | Original notebook cell 9, index 8, and cells 28–30, indices 27–29 | Writes atlas integer copies and peak images. Peak threshold `0.5` concerns fibre peaks. | These writes do not create tissue masks; the peak threshold is not a tissue threshold. |
    | [[legacy/supplied/preprocessing_scripts/code.sh:1|code.sh]] lines 1–54 | DICOM conversion, TOPUP, EDDY and QC. Lines 9–13 target a 2026 Laval 97-direction acquisition and hard-code 98 volumes. Line 20 requests manual editing of acquisition-direction signs. | A diffusion preprocessing example for another acquisition; no evidence it produced Mono's 2022 data. The documented manual step concerns phase encoding. |
    | [[legacy/supplied/preprocessing_scripts/code.sh:29|code.sh]] lines 29–31 | `-mul 0 -add 1 -bin` after the TOPUP mean. | Creates an all-ones image for finite input, despite the name `my_hifi_b0_brain_mask`. It does not extract a brain or classify GM/WM/CSF. |
    | [[legacy/supplied/preprocessing_scripts/sbatch_code.sh:12|sbatch_code.sh]] lines 12, 22–67 | FSL 6.0.4 cluster module; TOPUP/EDDY; same all-ones construction at lines 42–44. | No structural segmentation. That module version is not proof of the original masks' software version. |
    | [[legacy/supplied/preprocessing_scripts/distortionCorrectionTopup.sh:15|distortionCorrectionTopup.sh]] lines 15–71, 77–156, 158–290, 299–324 | Optional FLIRT alignment of blips/fMRI, acquisition-parameter construction, TOPUP and applytopup. | Its FLIRT registrations are for distortion-correction inputs or fMRI runs, not structural tissue masks. No GM/WM/CSF creation. |
    | [[notebooks/Mono_tractography_clean.ipynb|Clean notebook]] cell 1; cells 5–6, indices 4–5, IDs `9a7292a8`, `f7a064f0` | Explicitly omits preprocessing/registration; guards heavy work; loads the same masks, checks grid/range, and prints tissue sums. All code-cell execution counts are empty. | A companion tracking workflow, not a recovered segmentation pipeline. |
    | [[docs/START_HERE.md:3|START_HERE]] lines 3, 24–60 | States that Mono is supplied preprocessed and describes viewing existing aligned images/masks. Display minimum 0.5 hides zero background. | Context and viewing instructions; 0.5 is not evidence of a generation threshold. |
    | [[docs/TECHNICAL_REFERENCE.md:22|TECHNICAL_REFERENCE]] lines 22–24, 38–40 | Notes binary maps and explicitly excludes preprocessing and registration. | Prior observations, independently checked here. |
    
    All 30 original notebook cells and their text outputs, and all 9 clean notebook cells, were inspected. [[outputs/provenance/original_notebook_cells.txt|Original cell export]] and [[outputs/provenance/clean_notebook_cells.txt|clean cell export]] preserve code, execution counts and text outputs; embedded plots are identified rather than duplicated. None of the relevant saved outputs contains segmentation or tissue-warp commands.
    
    The rest of the project was inventoried, including hidden files, and searched for segmentation, mask, atlas, transform and threshold references. Additional learning scripts (`build_notebook.py`, `inspect_results.py`, `cluster/pilot.py`) also consume supplied masks. For example, [[src/capstone_mri/tractography/pilot.py:23|pilot.py lines 23–29]] loads them. The pilot result's `parameters.json` records tracking settings, not segmentation. Earlier context notes saying no pilot was run are therefore stale with respect to the supplied pilot artifacts; those artifacts still do not recover mask provenance.
    
    No native `T1_acpc` structural image, native GM/WM/CSF maps, segmentation parameters, ANTs registration script, registration log, or acquisition-parameter/configuration files were found. The bundled DSI Studio app and its installer are vendor software, not a subject processing record; a targeted search of its text files for these subject/transform names found no matches. Unrelated personal PDFs were not opened. See [[outputs/provenance/file_inventory.tsv|file inventory]] and [[outputs/provenance/search_hits.txt|search evidence]].
    
    ## Evidence from the images and transforms
    
    All names in this section are under `inputs/Mono20221220_Dec_78dir/`. The [[outputs/provenance/image_audit.json|image audit]] contains complete affines, qform/sform codes, descriptions, intents, values and transform parameters.
    
    | Artifact | Verified properties | Interpretation and limit |
    | --- | --- | --- |
    | `Mono20221220_gslider_78dir_t1.nii.gz` | 208 × 320 × 320; 0.5 mm isotropic; RAS voxel-axis directions; full-head image. | Available candidate structural acquisition. Its exact relationship to the segmentation input is unknown. |
    | `Mono20221220_gslider_78dir_t1_mask.nii.gz` | Same grid/affine as that T1; binary; 718,783 included voxels, or 89.848 mL. Header description `6.0.4:ddd0a010`. | A native structural brain mask exists. The header is a clue to FSL processing, not proof of BET, FAST, parameters, or tissue-mask provenance. |
    | b0 and DWI | 220 × 220 × 80 spatial grid; 1 mm isotropic; LAS voxel-axis directions. | A candidate diffusion reference grid is available. Which b0 image drove original registration is undocumented. |
    | All three `T1_acpc_*_mask_warped.nii.gz` | Same spatial grid and affine as b0/DWI; float64 storage containing only 0 and 1; all finite. | Ready to be loaded together spatially. Matching grids do not establish correct anatomical alignment. Blank descriptions/no NIfTI extensions reveal no generation command. |
    | `T1_to_DWI_transform/outputWarped.nii.gz` | Same diffusion grid; T1-like contrast in inspected views. | Consistent with structural anatomy mapped into diffusion space, as used by original cell 3. |
    | `T1_to_DWI_transform/outputInverseWarped.nii.gz` | 194 × 252 × 160; 0.5 mm; LPS voxel-axis directions; diffusion-like intensity range. | Under normal ANTs conventions, the fixed image mapped into the moving image grid. It is not the missing original T1 or an unwarped tissue map. |
    | `output0GenericAffine.mat`, `output1Warp.nii.gz`, `output1InverseWarp.nii.gz` | MATLAB v4 matrix with ITK `AffineTransform_double_3_3` parameters and fixed centre; vector displacement NIfTIs of shape 220 × 220 × 80 × 1 × 3. Both fields use the diffusion grid. | Strong evidence of an ITK/ANTs-style affine plus nonlinear registration. Exact program/version, metric, stages, regularization, convergence and interpolation are not recorded. |
    | `Yerkes_to_DWI_transform/` | A second affine/warp/inverse-warp and warped-image set exists. Its inverse-warped grid has 194 × 252 × 160 voxels, with LAS directions. | Consistent with a separate atlas/template registration. Its name alone does not identify the exact Yerkes version or show that it created the tissue masks. M132 regional labels are also not tissue classes. |
    | `outputWarped.nii.gz.rhesus.mz` | Gzip/MAT payload with mapping fields (`f2t_dis`, `t2f_dis`), dimensions, transforms and format version field `202408`. | Another mapping artifact; no segmentation command, tissue label table or creation history was recovered. Do not treat the version field as a processing date. |
    
    The structural grid recorded by the inverse-warped image differs from the supplied full-head T1 in dimensions, orientation and affine. **Hypothesis:** a cropped/reoriented, possibly ACPC-aligned T1 was used. The `T1_acpc` filenames reinforce that possibility. Cropping, ACPC alignment, bias correction and even use of this exact T1 acquisition remain unverified; grid differences alone cannot distinguish them. A different voxel grid can still share physical space, so shape differences do not themselves prove a missing anatomical transform.
    
    The b0 has qform code 0 and sform code 1; the audit uses the valid sform. Different voxel-axis directions across images are not by themselves a left/right error. Do not copy headers or flip arrays to make grids look alike.
    
    The available `f_wm`, `f_gm`, and `f_csf` arrays are not substitutes for native structural tissue maps. Direct inspection found zero nonzero values outside the supplied WM mask in each; `f_wm` and `f_gm` are nonzero at all 42,911 WM voxels. This is consistent with the notebook's WM-restricted RUMBA fit, and does not show how the supplied anatomical masks were made. See [[outputs/provenance/rumba_fraction_support.json|fraction support check]]. `predict.nii.gz` has 362 components, not a three-class structural segmentation; its generation is not documented here.
    
    ## Supported pipeline and remaining unknowns
    
    The supported outline is:
    
    ```text
    Structural acquisition and native brain mask are available
            |
            +-- structural preparation and tissue classification: missing recipe
            |       native or ACPC tissue maps: missing files
            |
            +-- structural to diffusion registration: saved transforms exist
                    original estimation and resampling commands: missing
                            |
                    final binary WM GM CSF maps in diffusion space
                            |
                    original notebook cell 4 loads maps
                            |
                    RUMBA fitting uses WM; CMC tracking uses all three maps
    ```
    
    **Verified:** supplied inputs, their grids/values, saved transform representations, and how the notebooks consume them.
    
    **Supported hypothesis:** structural classification followed by structural-to-DWI resampling, probably using an ACPC or prepared T1 and the saved ANTs-style transform set. Independent tissue masks could have been thresholded before or after warping. None of those alternatives is established by binary output values.
    
    **Unknown:** exact structural input(s), brain extraction and bias-correction method; segmentation package/version; atlas/priors or trained model; tissue label IDs; handling of subcortical GM, cerebellum and vessels; segmentation parameters; thresholds; morphology/manual edits; ACPC landmarks/transforms; registration fixed/moving images and optimizer settings; mask resampling direction/order/interpolation and output reference. FAST, SPM, Atropos, atlas propagation and manual segmentation all remain possibilities, not identified original methods.
    
    ## Registration and resampling to reproduce after recovering the inputs
    
    The following is a **conditional recipe, not a recovered command and not executed**. First verify that the saved forward transforms were estimated with a structural image as moving and a diffusion image as fixed, and that native tissue inputs share that moving image's physical coordinates. Replaying the structural image should reproduce the saved `outputWarped` before replaying masks.
    
    For that case, the standard ANTs image-resampling list is forward warp followed by affine on the command line. The rightmost listed transform is applied first. The inverse list uses the inverted affine followed by the inverse warp; do not invert a nonlinear field using the affine inversion flag. A 3D b0 from the exact diffusion output space can define the output grid. [ANTs forward and inverse transform guide](https://github.com/ANTsX/ANTs/wiki/Forward-and-inverse-warps-for-warping-images,-pointsets-and-Jacobians).
    
    ```sh
    # Illustration only: these environment variables have NOT been populated/run.
    # TISSUE must be an unwarped tissue image in the verified moving structural space.
    antsApplyTransforms -d 3 -i "$TISSUE" -r "$B0_REFERENCE" \
      -o "$NEW_OUTPUT" -n NearestNeighbor \
      -t "$T1_TO_DWI/output1Warp.nii.gz" \
      -t "$T1_TO_DWI/output0GenericAffine.mat"
    
    # Reverse IMAGE resampling, if needed for QC; reference is the moving structural image.
    antsApplyTransforms -d 3 -i "$DIFFUSION_IMAGE" -r "$STRUCTURAL_REFERENCE" \
      -o "$NEW_REVERSE_OUTPUT" -n Linear \
      -t "[$T1_TO_DWI/output0GenericAffine.mat,1]" \
      -t "$T1_TO_DWI/output1InverseWarp.nii.gz"
    ```
    
    Nearest-neighbour preserves binary labels; `GenericLabel` is another label-preserving option, with potentially different boundaries. Linear interpolation is an appropriate candidate for continuous tissue maps. The original interpolation is unknown: binary values cannot distinguish nearest-neighbour from later thresholding. [ANTs interpolation documentation](https://antsx.github.io/ANTsR/reference/antsApplyTransforms.html).
    
    If segmentation was done in template coordinates or in a separately aligned structural space, the missing template-to-subject or structural-space transform must be included. Compose the verified chain and resample once where possible. The separate Yerkes set must not be inserted merely because it exists. ITK/ANTs affine files are not interchangeable with FLIRT matrices; their physical-coordinate conventions and fixed centres matter.
    
    For soft maps, specify how outside-brain zeros, interpolation, bounds and tissue sums will be handled. Preserve the original soft maps and record any renormalization or conversion to hard labels. For a new hard segmentation, warping one multiclass label image and splitting afterwards can enforce exclusivity. That is a new design choice and would not reproduce the observed overlapping masks automatically.
    
    ## Quality checks already performed
    
    | Tissue | Included voxels | Volume in diffusion space | Median aligned T1 intensity |
    | --- | ---: | ---: | ---: |
    | WM | 42,911 | 42.911 mL | 1360.1 |
    | GM | 37,674 | 37.674 mL | 1123.8 |
    | CSF | 10,187 | 10.187 mL | 840.8 |
    
    These are mask occupancies after warping, not corrected native anatomical volume estimates. T1 intensities are arbitrary scanner units. Their ordering is consistent with the tissue names but does not validate classification.
    
    The union contains 90,658 voxels. There are **114 overlapping voxels**: 100 WM/GM and 14 WM/CSF; no GM/CSF overlap or triple overlap. Thus the sum is 2 at 114 voxels, 1 at 90,544 and 0 elsewhere. This is about 0.126% of the union. A common exclusive label image resampled identically and then split would remain exclusive, so that simple history alone does not explain these maps. Separate processing, differing resampling, thresholds or edits could explain the overlap; the original cause is unknown. Existing masks were preserved.
    
    Six-neighbour connected-component checks found 100 WM components, 6 GM components and 1,199 CSF components. The largest WM and GM components contain over 99% of their respective masks; the largest CSF component contains 43%. Sulcal CSF can be disconnected at 1 mm, so these counts do not justify automatic component removal.
    
    Three saved views were inspected: [[outputs/provenance/diffusion_mask_qc.png|orthogonal diffusion and tissue views]], [[outputs/provenance/axial_mask_qc.png|eight axial tissue views]], and [[outputs/provenance/native_brain_mask_qc.png|native T1 brain-mask views]]. They show broadly corresponding head/brain structures and tissue placement. In the displayed inferior regions, WM covers a broad cerebellar area; cortical folia and deep nuclei deserve expert review for possible inclusion in WM. This is an inspection flag, not a confirmed segmentation error. Static representative slices do not establish full-volume alignment or classification quality.
    
    ### Checks for the reproduction runs
    
    1. **Structural preparation:** inspect the native brain boundary in all planes, especially frontal/temporal poles, cerebellum, brainstem and dura. Check bias fields and loss of cortex. Record any landmark selection or manual edits with before/after files.
    2. **Registration:** overlay the replayed T1 on the exact b0 using toggling, transparency and checkerboards. Review the brain outline, ventricles, callosal region, poles and cerebellum. Check left/right using a known anatomical marker or acquisition evidence. Record local discrepancies in millimetres; agreeing headers alone are insufficient. Review the affine stage and nonlinear deformation/Jacobian for implausible distortions when available.
    3. **Classification:** view each tissue on structural anatomy before and after resampling. Check cortical GM ribbon, subcortical nuclei, cerebellar cortex, ventricular/sulcal CSF and deep WM. Verify the label table rather than trusting filenames or intensity ordering alone.
    4. **Numerical checks:** verify shape, affine, valid spatial forms, finite values and value range; compare overlaps, holes inside a separately validated brain mask, connected components and tissue volumes. The current union is not an independent brain mask and cannot establish whether there are missing brain voxels.
    5. **Baseline comparison:** compare each regenerated binary map to the supplied map using Dice/Jaccard, disagreement counts and boundary overlays; inspect disagreements spatially. Replaying original native inputs with original commands should ideally give identical label arrays, allowing documented software/numerical differences. Dice against a supplied mask measures reproduction, not anatomical truth. For soft outputs retain value distributions and tissue-sum checks; establish their anatomical quality separately.
    
    ## Reproduce Mono before processing another subject
    
    1. **Available now:** retain supplied maps as immutable baseline inputs; use the saved audit, hashes and views to review their anatomy with Dr. Shmuel. Existing tracking can reuse these masks without regenerating segmentation. No new segmentation is necessary merely to inspect or reuse the supplied results.
    2. **Recover the missing inputs:** obtain the actual prepared T1, native labels/PVEs, structural preparation transforms and registration/resampling commands. Confirm the intended tissue definitions and whether binary inputs to CMC were deliberate.
    3. **Reproduce resampling first:** on an allocated compute node, use the original software/version to replay structural-to-DWI mapping into a new output directory. Compare the structural replay to `outputWarped`, then replay each native tissue map and compare with the supplied masks. An exact replay is currently blocked by missing inputs and command history, not by an absent final mask.
    4. **Reproduce segmentation next:** run structural preparation and classification from the identified acquisition; compare outputs in structural space before diffusion resampling. Save logs, configuration, versions, hashes and manual edits. This isolates segmentation differences from registration differences.
    5. **If the recipe cannot be recovered:** run a selected macaque-specific replacement on Mono as a separately named experiment. Review native and diffusion-space results and compare with the supplied maps. Agreement is informative but cannot recover historical provenance. Settle the replacement's tissue and PVE policies before applying it to new subjects.
    
    ## Macaque replacement approaches if the original recipe remains unavailable
    
    The missing generating code was established before researching these options. None below is evidence of how Mono's existing masks were created.
    
    ### Subject segmentation with macaque priors
    
    **Proposed first option:** evaluate an ANTs/Atropos-based Macapype workflow with macaque priors on Mono. Macapype organizes preparation, brain extraction and template-informed tissue segmentation and exposes parameter files. Its primary software paper describes ANTs Atropos or SPM segmentation. [Meunier et al. 2026](https://joss.theoj.org/papers/10.21105/joss.10203.pdf).
    
    The documented CLI accepts T1 alone or T1 with T2, species selection, explicit parameters, native-space export and sequential processing. The project supplies no T2; start from a documented T1-only configuration. Stage a copy with BIDS naming, pin the software/container and template, record cropping, and request one processing worker initially. Confirm native-space exports rather than assuming every derivative is native: Macapype distinguishes stereo and native outputs. [Macapype commands](https://macatools.github.io/macapype/command.html), [derivative spaces and tissue outputs](https://macatools.github.io/macapype/derivatives.html).
    
    This is a subject-image classification route. Native probability outputs should not automatically be called calibrated PVEs; verify their definition and compatibility with the intended tracking criterion. Test brain extraction and prior alignment before accepting tissue classes. No package/container was installed or workflow executed here.
    
    ### Transfer an NMT tissue segmentation to the subject
    
    AFNI's `@animal_warper` can align subject anatomy to a template and bring integer segmentation followers back into subject space; it also provides brain masking and QC outputs. It is an atlas-propagation route, which should be distinguished from fitting classes from that subject's intensities. [Official animal_warper help](https://afni.nimh.nih.gov/pub/dist/doc/program_help/@animal_warper.html).
    
    NMT v2 provides symmetric/asymmetric variants, a brain mask and five-class tissue segmentation, including a 0.5 mm variant suitable for an initial evaluation at this acquisition's structural resolution. CHARM is a cortical regional atlas, distinct from the tissue segmentation. [Official NMT contents](https://afni.nimh.nih.gov/pub/dist/doc/htmldoc/nonhuman/macaque_tempatl/template_nmtv2.html). The primary NMT pipeline paper documents template tissue segmentation and manual refinements; that template history does not imply that Mono was processed that way. [Jung et al. 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC9272767/).
    
    The AFNI developers show an NMT label table with CSF=1, cortical GM=2, subcortical GM=3, WM=4 and blood vasculature=5. Check the actual downloaded release's label table. A candidate three-tissue mapping is CSF={1}, GM={2,3}, WM={4}, with vessels handled explicitly as an additional excluded class rather than silently assigned. That mapping requires anatomical/tracking agreement; it is not recovered Mono metadata. Atlas-derived hard labels do not become measured tissue fractions simply by smoothing. [Developer label-table explanation](https://discuss.afni.nimh.nih.gov/t/nmt-v2-probabilisitic-tissue-segmentation-masks/7376/2).
    
    ### FAST as a comparison workflow
    
    FAST can fit three tissue classes and estimate bias and partial volumes from a brain-extracted T1. A candidate starting command is `fast -t 1 -n 3 -B -b -o NEW_OUTPUT_PREFIX BRAIN_ONLY_T1`; these are proposed settings, not original parameters. Use a macaque-reviewed brain extraction and avoid invoking human atlas priors through default human anatomical wrappers. FAST's documented command supports this intensity-based comparison, but its suitability for this macaque must be evaluated. [Official FAST documentation](https://fsl.fmrib.ox.ac.uk/fsl/docs/structural/fast.html).
    
    For standard three-class T1 output the conventional PVE order is CSF, GM, WM, but verify spatial class identity for the actual run. The official practical illustrates CSF `pve_0`, GM `pve_1`, and checking that tissue fractions sum to one. Keep soft outputs and explicitly define any later hard-label conversion; an arbitrary 0.5 threshold would create a new method. [FSL segmentation practical](https://fsl.fmrib.ox.ac.uk/fslcourse/graduate/lectures/practicals/seg_struc/).
    
    ## Inputs and assumptions to change for new data
    
    Use [[configs/subject_manifest.template.json|the subject manifest worksheet]] to collect these values. It intentionally leaves unknown parameters empty and is not a runnable segmentation configuration.
    
    | Setting | Existing assumption to replace |
    | --- | --- |
    | Subject/session and files | Replace every `Mono20221220`, `Mono_Dec_78dir`, acquisition-specific basename, Linux/Windows path and output prefix. `MONO_DATA` changes the clean notebook directory but does not generalize its hard-coded filenames. |
    | Structural inputs | Supply that subject's T1, optional T2, brain mask, preparation history and segmentation input. Never reuse Mono's native masks or structural transforms on a new animal. |
    | Tissue definitions | Pin the segmentation package/model/template version, label mapping, thresholds, manual edits, output type and treatment of cerebellum/deep GM/vessels. No original values are available to copy. |
    | Diffusion reference | Use a 3D reference from that subject's final corrected DWI space. Check coverage, voxel size, affines and distortion correction. A first DWI volume is not necessarily an unweighted b0. |
    | Acquisition metadata | Replace number of volumes, gradients, reverse-phase data, phase-encoding vectors/signs and total readout time. Mono's JSON has custom `direction`/`readout` fields, while the helper expects BIDS-like `PhaseEncodingDirection`/`TotalReadoutTime`. AP/PA variable names do not establish actual direction signs. |
    | Registration | Estimate new subject-specific transforms with documented fixed/moving inputs. Preserve any native-to-ACPC/template chain, direction, order, reference and interpolation. Saved Mono transforms are not reusable for a different animal. |
    | Tracking | Recheck the physical voxel size instead of copying original `average_voxel_size=1.0`. Soft tissue maps need an explicitly documented WM seed rule; blindly seeding every nonzero interpolated probability can seed outside intended WM. |
    | Compute and outputs | Replace cluster account/module/resource/email settings and output paths. Use a new subject/run directory, a locked environment, versioned configuration and measured resource use. |
    
    Do not run the provided preprocessing scripts unchanged. Besides targeting another acquisition, they use an all-ones EDDY mask; `code.sh` line 54 passes literal `bval`; the sbatch PA QC call at line 67 uses the AP gradient paths; and both QC runs target the same output directory. These observations are reasons to recover and review the actual Mono recipe, not a reconstruction of missing tissue segmentation.
    
    ## Materials to request from Dr Shmuel
    
    The short request is saved in [[docs/provenance/REQUEST_FOR_DR_SHMUEL.txt|REQUEST_FOR_DR_SHMUEL.txt]]. Request:
    
    1. The segmentation script or exact GUI workflow, commands/logs, versions, atlas/priors/model, class table, thresholds, morphology and manual edits; confirm tissue definitions and binary CMC intent.
    2. The actual prepared structural image, brain-extracted/bias-corrected inputs and brain mask, plus native tissue labels/PVEs before warping; identify any additional structural acquisition or T2.
    3. Structural-to-DWI registration and mask-resampling commands/logs, exact moving/fixed/reference files, transform direction/order, interpolation and thresholding stage.
    4. Cropping, reorientation and ACPC scripts/transforms/landmarks linking the supplied full-head T1 to the prepared structural space, with QC if available.
    5. The actual Mono diffusion-reference preprocessing recipe and acquisition/configuration files, plus the Yerkes/M132 atlas identity and whether those transforms contributed to the tissue masks.
    
    ## Execution record and deliverables
    
    **Executed:** read the named sources and additional relevant project code; exported notebook cells/text outputs; inventoried files; searched provenance references; read all NIfTI headers; inspected bounded scalar 3D images; parsed small affine/MAT artifacts; computed mask values, overlap, components and intensity checks; inspected RUMBA fraction support; generated and viewed three PNGs; consulted linked official documentation and primary research. Python used the existing read-only FSL environment with NumPy, NiBabel and SciPy. No packages were installed into it.
    
    **Not executed:** original notebooks, DWI/fODF fitting or tracking, preprocessing, new brain extraction, tissue segmentation, registration estimation, ANTs resampling, replacement workflows, cluster jobs, or contact with Dr. Shmuel. No complete reusable mask generator was prepared because the required original algorithm and inputs are absent. The manifest is a worksheet, and the ANTs/FAST commands are documented proposals only. `antsApplyTransforms` and `antsRegistration` were not found on the checked shell PATH; no installation was attempted.
    
    Source files were not edited. Source hashes are in [[outputs/provenance/source_sha256.json|source_sha256.json]]. New outputs live only in `__OUT__`. Large DWI/fODF/peak arrays were never materialized. The inspection scripts read 3D arrays sequentially; the 11.2 GB float64 fODF remains untouched. The final audit process measured a maximum resident set size of 379,338,752 bytes (about 362 MiB), with zero swaps; see [[outputs/provenance/audit_resource_usage.txt|audit resource usage]]. This measurement applies to the audit, not to the proposed segmentation workflows. Proposed segmentation and nonlinear registration should start on an allocated cluster node with one subject, restrained threading and measured peak RSS rather than assume they fit this 8 GB Mac. No specific cluster memory requirement has been established for those proposed workflows.
    
    To rerun the two local inspection scripts from the project root:
    
    ```sh
    /Users/talsmith/fsl/bin/python src/capstone_mri/provenance/inspect_masks.py
    /Users/talsmith/fsl/bin/python src/capstone_mri/provenance/qc.py
    ```
    
    They regenerate only investigation outputs. [[src/capstone_mri/provenance/inspect_masks.py|inspect_masks.py]] records header/numerical evidence; [[src/capstone_mri/provenance/qc.py|make_qc_views.py]] creates the views. The report generator is [[src/capstone_mri/provenance/report.py|write_report.py]].
    '''
    text=text.replace('__ROOT__',str(ROOT)).replace('__OUT__',str(OUT))
    def link(m):
     path,label=m.group(1).split('|',1)
     return f'[{label}](<{ROOT}/{path}>)'
    text=re.sub(r'\[\[([^\]]+)\]\]',link,text)
    (OUT/'REPORT.md').write_text(text)
    print('Wrote REPORT.md',len(text.split()),'words')


if __name__ == "__main__":
    main()
