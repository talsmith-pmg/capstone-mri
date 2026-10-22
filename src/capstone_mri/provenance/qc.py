"""Preserved static mask QC views; does not register or segment."""

def main():
    """Static inspection views of supplied images; does not register or segment."""
    from pathlib import Path
    import numpy as np
    import nibabel as nib
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from capstone_mri.paths import mono_data, outputs_dir
    import os
    OUT=Path(os.environ.get('CAPSTONE_INSPECTION_OUTPUT', outputs_dir() / 'provenance'))
    OUT.mkdir(parents=True, exist_ok=True)
    DATA=mono_data()
    b0=np.asarray(nib.load(DATA/'b0_Mono20221220_gslider_78dir_dwi.nii.gz').dataobj,dtype=np.float32)
    t1=np.asarray(nib.load(DATA/'T1_to_DWI_transform/outputWarped.nii.gz').dataobj,dtype=np.float32)
    m=[np.asarray(nib.load(DATA/f'T1_acpc_{t}_mask_warped.nii.gz').dataobj,dtype=np.uint8) for t in ['wm','gm','csf']]
    sum_=sum(m); union=sum_>0
    idx=np.argwhere(union); lo=idx.min(0)-5; hi=idx.max(0)+6; center=np.rint(idx.mean(0)).astype(int)
    rgba=np.zeros(b0.shape+(4,),dtype=np.float32)
    for a,c in zip(m,[(0,1,1),(1,.45,.1),(.3,.45,1)]): rgba[a>0]=(*c,.5)
    rgba[sum_>1]=(1,0,1,1)
    def sl(a,axis,k): return np.take(a,k,axis=axis).swapaxes(0,1)
    # Array-axis views; explicitly labelled to avoid implying radiological convention.
    fig,axs=plt.subplots(3,3,figsize=(11,10))
    for row,axis in enumerate([2,1,0]):
     k=int(center[axis]); axes=[x for x in range(3) if x!=axis]
     extent=(lo[axes[0]],hi[axes[0]],lo[axes[1]],hi[axes[1]])
     for col,base in enumerate([b0,t1,t1]):
      ax=axs[row,col]; ax.imshow(sl(base,axis,k),origin='lower',cmap='gray',vmin=0,vmax=200 if col==0 else 1700)
      if col==2: ax.imshow(sl(rgba,axis,k),origin='lower')
      ax.set_xlim(extent[:2]); ax.set_ylim(extent[2:]); ax.set_title(f'{["b0","Aligned T1","T1 with supplied masks"][col]} | {"xyz"[axis]}={k}')
      ax.set_xlabel('voxel '+ 'xyz'[axes[0]]+' increasing '+'LAS'[axes[0]])
      ax.set_ylabel('voxel '+ 'xyz'[axes[1]]+' increasing '+'LAS'[axes[1]])
    fig.legend(handles=[Patch(color=c,label=t) for c,t in [('cyan','WM'),('#ff731a','GM'),('#4c73ff','CSF'),('magenta','overlap')]],loc='lower center',ncol=4)
    fig.suptitle('Supplied Mono images in the diffusion grid | inspection views, not anatomical validation')
    fig.tight_layout(rect=(0,.045,1,.96)); fig.savefig(OUT/'diffusion_mask_qc.png',dpi=150); plt.close(fig)
    fig,axs=plt.subplots(2,4,figsize=(14,8))
    zs=np.linspace(max(0,lo[2]+6),min(b0.shape[2]-1,hi[2]-6),8).round().astype(int)
    for ax,z in zip(axs.ravel(),zs):
     ax.imshow(t1[:,:,z].T,origin='lower',cmap='gray',vmin=0,vmax=1700)
     ax.imshow(rgba[:,:,z].swapaxes(0,1),origin='lower'); ax.set_xlim(lo[0],hi[0]); ax.set_ylim(lo[1],hi[1]); ax.set_title(f'z={z}'); ax.set_xlabel('x increases leftward anatomically'); ax.set_ylabel('y increases anteriorly')
    fig.suptitle('Axial sampling | cyan WM, orange GM, blue CSF, magenta overlap | voxel array views')
    fig.tight_layout(rect=(0,0,1,.95)); fig.savefig(OUT/'axial_mask_qc.png',dpi=150); plt.close(fig)
    del b0,t1,m,rgba
    native=np.asarray(nib.load(DATA/'Mono20221220_gslider_78dir_t1.nii.gz').dataobj,dtype=np.float32)
    mask=np.asarray(nib.load(DATA/'Mono20221220_gslider_78dir_t1_mask.nii.gz').dataobj,dtype=np.uint8)
    c=np.rint(np.argwhere(mask>0).mean(0)).astype(int)
    fig,axs=plt.subplots(1,3,figsize=(13,5))
    for ax,axis in zip(axs,[2,1,0]):
     k=int(c[axis]); a=sl(native,axis,k); ms=sl(mask,axis,k); vmax=np.percentile(a[ms>0],99)
     ax.imshow(a,origin='lower',cmap='gray',vmin=0,vmax=vmax); ax.contour(ms,levels=[.5],colors=['lime'],linewidths=.7)
     axes=[x for x in range(3) if x!=axis]
     ax.set_title(f'native T1 + brain mask | {"xyz"[axis]}={k}'); ax.set_xlabel('voxel '+'xyz'[axes[0]]+' increases '+'RAS'[axes[0]]);ax.set_ylabel('voxel '+'xyz'[axes[1]]+' increases '+'RAS'[axes[1]])
    fig.suptitle('Supplied structural image and native mask | green boundary | representative slices')
    fig.tight_layout(rect=(0,0,1,.94));fig.savefig(OUT/'native_brain_mask_qc.png',dpi=150);plt.close(fig)
    print('Wrote three QC PNGs; no image data changed.')


if __name__ == "__main__":
    main()
