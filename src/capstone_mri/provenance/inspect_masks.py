"""Preserved low-memory mask provenance audit; output goes to outputs/."""

def main():
    """Read-only, low-memory MRI provenance and mask QC. Writes only beside this script."""
    from pathlib import Path
    import json, gzip, io, hashlib, platform
    import nibabel as nib
    import numpy as np
    from scipy.io import loadmat
    from scipy import ndimage
    from capstone_mri.paths import project_root, mono_data, outputs_dir
    import os
    ROOT=project_root()
    DATA=mono_data()
    OUT=Path(os.environ.get('CAPSTONE_INSPECTION_OUTPUT', outputs_dir() / 'provenance'))
    OUT.mkdir(parents=True, exist_ok=True)
    ref=nib.load(DATA/'b0_Mono20221220_gslider_78dir_dwi.nii.gz')
    report={'environment':{'python':platform.python_version(),'nibabel':nib.__version__,'numpy':np.__version__},'images':{},'affine_transforms':{}}
    for p in sorted(DATA.rglob('*.nii.gz')):
     im=nib.load(p); h=im.header
     d={'shape':list(im.shape),'zooms':list(map(float,h.get_zooms())), 'dtype':str(im.get_data_dtype()),'axes':nib.aff2axcodes(im.affine),'affine_RAS_mm':im.affine.tolist(),'qform_code':int(h['qform_code']),'sform_code':int(h['sform_code']),'qform_matches_sform':bool(np.allclose(im.get_qform(),im.get_sform())),'units':h.get_xyzt_units(),'intent':h.get_intent(),'descrip':bytes(h['descrip']).rstrip(b'\0').decode(errors='replace'),'aux_file':bytes(h['aux_file']).rstrip(b'\0').decode(errors='replace'),'extensions':[str(x) for x in h.extensions],'same_grid_as_b0':im.shape[:3]==ref.shape and bool(np.allclose(im.affine,ref.affine))}
     # Only small scalar 3D images: never materialize DWI/fODF/vector warps.
     if len(im.shape)==3 and np.prod(im.shape)<25_000_000:
      a=np.asarray(im.dataobj); finite=np.isfinite(a)
      d.update(min=float(a[finite].min()),max=float(a[finite].max()),nonfinite=int((~finite).sum()),nonzero=int(np.count_nonzero(a)))
      if 'mask' in p.name:
       v,c=np.unique(a,return_counts=True); d['value_counts']={str(float(x)):int(y) for x,y in zip(v,c)}
      del a,finite
     report['images'][str(p.relative_to(DATA))]=d
    for p in DATA.rglob('*.mat'):
     m=loadmat(p); report['affine_transforms'][str(p.relative_to(DATA))]={k:v.tolist() for k,v in m.items() if not k.startswith('__')}
    p=DATA/'T1_to_DWI_transform/outputWarped.nii.gz.rhesus.mz'
    b=gzip.open(p,'rb').read(); report['mz']={'decompressed_bytes':len(b),'prefix_hex':b[:80].hex()}
    try:
     m=loadmat(io.BytesIO(b)); report['mz']['mat_fields']={k:{'shape':list(v.shape),'dtype':str(v.dtype),'preview':v.ravel()[:50].tolist()} for k,v in m.items() if not k.startswith('__')}
    except Exception as e: report['mz']['parse_error']=str(e)
    masks={t:np.asarray(nib.load(DATA/f'T1_acpc_{t}_mask_warped.nii.gz').dataobj,dtype=np.uint8) for t in ['wm','gm','csf']}
    sum_=sum(masks.values()); union=sum_>0
    q={'tissue_sum_counts':{str(int(v)):int(c) for v,c in zip(*np.unique(sum_,return_counts=True))},'union_voxels':int(union.sum()),'pairwise_overlap_voxels':{a+'_'+b:int(((masks[a]>0)&(masks[b]>0)).sum()) for a,b in [('wm','gm'),('wm','csf'),('gm','csf')]},'voxel_volume_mm3':float(abs(np.linalg.det(ref.affine[:3,:3]))),'tissues':{}}
    t1=np.asarray(nib.load(DATA/'T1_to_DWI_transform/outputWarped.nii.gz').dataobj,dtype=np.float32)
    for t,a in masks.items():
     labels,n=ndimage.label(a>0); counts=np.bincount(labels.ravel())[1:]
     q['tissues'][t]={'voxels':int(a.sum()),'volume_mm3':float(a.sum()*q['voxel_volume_mm3']),'six_connected_components':n,'largest_component_voxels':int(counts.max()),'largest_component_fraction':float(counts.max()/a.sum()),'aligned_T1_intensity_percentiles_10_50_90':np.percentile(t1[a>0],[10,50,90]).tolist()}
    report['qc']=q
    (OUT/'image_audit.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({'images':{k:{x:d[x] for x in ['shape','zooms','axes','dtype','descrip','same_grid_as_b0'] if x in d} for k,d in report['images'].items() if any(s in k for s in ['_t1','T1_acpc','T1_to_DWI','Yerkes'])},'affine_transforms':report['affine_transforms'],'mz':report['mz'],'qc':q},indent=2))
    # Hash the requested code and small relevant artifacts, excluding large image data.
    paths=[ROOT/'docs/START_HERE.md',ROOT/'docs/TECHNICAL_REFERENCE.md',ROOT/'notebooks/Mono_tractography_clean.ipynb',ROOT/'legacy/supplied/Rumba_macaque_78dir.ipynb',*sorted((ROOT/'legacy/supplied/preprocessing_scripts').glob('*.sh')),*sorted(DATA.glob('T1_acpc*')), *sorted(DATA.rglob('*.mat'))]
    (OUT/'source_sha256.json').write_text(json.dumps({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},indent=2))


if __name__ == "__main__":
    main()
