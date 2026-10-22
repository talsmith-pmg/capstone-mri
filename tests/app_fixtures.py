"""Tiny synthetic fixtures only; no supplied research data is read."""
import json
from pathlib import Path
import numpy as np
import nibabel as nib


def fixture(directory, affine=None):
    p = Path(directory)
    p.mkdir(parents=True, exist_ok=True)
    affine = np.eye(4) if affine is None else affine
    shape = (12, 12, 6)
    data = np.indices(shape).sum(axis=0).astype(np.float32)
    ref = nib.Nifti1Image(data, affine)
    nib.save(ref, p / 'reference.nii.gz')
    for name, x in [('A', 1), ('B', 9), ('C', 5)]:
        mask = np.zeros(shape, dtype=np.uint8); mask[x, :, :] = 1
        nib.save(nib.Nifti1Image(mask, affine), p / (name + '.nii.gz'))
    lines = [np.array([[1, 2, 2], [9, 2, 2]], dtype=np.float32),
             np.array([[9, 3, 2], [1, 3, 2]], dtype=np.float32),
             np.array([[2, 8, 2], [8, 8, 2]], dtype=np.float32),
             np.array([[1, 4, 2], [9, 4, 2], [1, 4, 2]], dtype=np.float32)]
    lines = [nib.affines.apply_affine(affine, s) for s in lines]
    tract = nib.streamlines.Tractogram(lines, affine_to_rasmm=np.eye(4), data_per_streamline={'weight': np.array([[1], [2], [3], [4]], dtype=np.float32)},
                                      data_per_point={'scalar': [np.arange(len(s), dtype=np.float32)[:, None] for s in lines]})
    header = nib.streamlines.TrkFile.create_empty_header();header['dimensions'] = shape;header['voxel_to_rasmm'] = affine;header['voxel_sizes'] = ref.header.get_zooms()[:3]
    nib.streamlines.TrkFile(tract, header=header).save(p / 'tracts.trk')
    r = {'version': 1, 'name': 'Synthetic endpoint experiment', 'tractogram': str((p / 'tracts.trk').resolve()),
         'reference': str((p / 'reference.nii.gz').resolve()), 'space': 'Synthetic test grid', 'alignment_confirmed': True,
         'regions': {n: {'path': str((p / (n + '.nii.gz')).resolve())} for n in ('A', 'B', 'C')},
         'selection': {'pair': ['A', 'B'], 'mode': 'endpoints'}, 'density': True,
         'preview': {'sample_size': 4, 'seed': 0}}
    (p / 'recipe.json').write_text(json.dumps(r, indent=2))
    return r
