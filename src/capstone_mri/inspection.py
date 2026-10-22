"""Preserved bounded result inspection. No full DWI/fODF array loads."""

def main():
    """Low-memory inspection: never loads a full DWI or fODF array."""
    from pathlib import Path
    import json, importlib.util
    import nibabel as nib
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from capstone_mri.paths import project_root, mono_data, outputs_dir
    import os
    ROOT = project_root()
    DATA = mono_data()
    OUT = Path(os.environ.get('CAPSTONE_INSPECTION_OUTPUT', outputs_dir() / 'learning'))
    OUT.mkdir(parents=True, exist_ok=True)
    b0 = nib.load(DATA/'b0_Mono20221220_gslider_78dir_dwi.nii.gz')
    report = {'dependencies': {m: bool(importlib.util.find_spec(m)) for m in ['numpy','nibabel','dipy','pandas','matplotlib','seaborn','tqdm','h5py','nbformat','jupyter']}, 'images': {}, 'tractograms': {}}
    for f in sorted(DATA.rglob('*.nii.gz')):
     im=nib.load(f)
     report['images'][str(f.relative_to(DATA))]={'shape':list(im.shape),'dtype':str(im.get_data_dtype()),'axes':nib.aff2axcodes(im.affine),'float64_GB':float(np.prod(im.shape)*8/1e9),'same_grid_as_b0':im.shape[:3]==b0.shape and bool(np.allclose(im.affine,b0.affine))}
    for name in ['T1_acpc_wm_mask_warped.nii.gz','T1_acpc_gm_mask_warped.nii.gz','T1_acpc_csf_mask_warped.nii.gz','M132_left_label_in_Mono_Dec_HCP.nii.gz','M132_right_label_in_Mono_Dec_HCP.nii.gz']:
     a=np.asarray(nib.load(DATA/name).dataobj)
     report['images'][name].update(min=float(np.nanmin(a)),max=float(np.nanmax(a)),finite=bool(np.isfinite(a).all()),integer_valued=bool(np.allclose(a,np.rint(a))),unique_values=np.unique(a).tolist() if 'label' in name else None)
    fig, axs=plt.subplots(1,3,figsize=(13,5))
    z=40
    axs[0].imshow(np.asarray(b0.dataobj[:,:,z]).T,origin='lower',cmap='gray'); axs[0].set_title('b0 slice z=40 (voxel axes)')
    axs[1].imshow(np.asarray(b0.dataobj[:,:,z]).T,origin='lower',cmap='gray')
    wm=nib.load(DATA/'T1_acpc_wm_mask_warped.nii.gz')
    axs[1].imshow(np.ma.masked_less_equal(np.asarray(wm.dataobj[:,:,z]).T,0),origin='lower',cmap='autumn',alpha=.5); axs[1].set_title('b0 + supplied WM map')
    for f in sorted(DATA.glob('*.trk')):
     t=nib.streamlines.load(f,lazy_load=True)
     lines=[]
     for i,s in enumerate(t.streamlines):
      if i>=1000: break
      lines.append(s)
     report['tractograms'][f.name]={'header_streamlines':int(t.header['nb_streamlines']),'sample_size':len(lines),'same_affine_as_b0':bool(np.allclose(t.header['voxel_to_rasmm'],b0.affine))}
     if 'more_iter' in f.name:
      axs[2].imshow(np.asarray(b0.dataobj[:,:,z]).T,origin='lower',cmap='gray')
      for s in lines:
       vox=nib.affines.apply_affine(np.linalg.inv(b0.affine),s)
       near=np.abs(vox[:,2]-z)<1
       if near.any(): axs[2].scatter(vox[near,0],vox[near,1],s=.2,alpha=.2,c='cyan')
      axs[2].set_title('First 1,000 tracks: points near z=40\nordered sample, not representative')
    for ax in axs: ax.set_xlabel('voxel x'); ax.set_ylabel('voxel y')
    fig.tight_layout(); fig.savefig(OUT/'orientation.png',dpi=140); plt.close(fig)
    (OUT/'inspection.json').write_text(json.dumps(report,indent=2))
    print('Wrote orientation.png and inspection.json; source files untouched.')


if __name__ == "__main__":
    main()
