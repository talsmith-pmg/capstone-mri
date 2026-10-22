"""Lazy world-coordinate tract I/O with supported TRK metadata preservation."""
from pathlib import Path
import numpy as np
import nibabel as nib


def load_tracks(path, reference):
    if Path(path).suffix.lower() not in ('.trk', '.tck'):
        raise ValueError('Only uncompressed TRK and TCK inputs are supported')
    obj = nib.streamlines.load(str(path), lazy_load=True)
    if Path(path).suffix.lower() == '.trk':
        h = obj.header
        if not np.array_equal(h['dimensions'], reference.shape) or not np.allclose(h['voxel_to_rasmm'], reference.affine, rtol=0, atol=1e-4):
            raise ValueError('TRK header grid/affine differs from reference')
    return obj


def world_items(obj):
    # NiBabel 5.4 LazyTractogram.data bypasses pending transforms when backed
    # by a data function. Pair its public world-coordinate streamlines with
    # raw metadata explicitly; never infer coordinates from raw items.
    from nibabel.streamlines.tractogram import TractogramItem
    for points, item in zip(obj.streamlines, obj.tractogram):
        yield TractogramItem(points, item.data_for_streamline, item.data_for_points)


def write_tracks(path, generator, reference):
    """Single-pass TRK v2 writer with explicit RAS-mm to TrackVis conversion.

    Avoids LazyTractogram.data's pending-transform bypass in NiBabel 5.4.
    Uses NiBabel's format definitions and affine helpers, not a guessed offset.
    """
    import struct
    from nibabel.streamlines.trk import header_2_dtype, get_affine_rasmm_to_trackvis, encode_value_in_name
    header = np.zeros((), dtype=header_2_dtype)
    defaults = nib.streamlines.TrkFile.create_empty_header()
    for key, value in defaults.items():
        if key in header.dtype.names:
            header[key] = value
    header['dimensions'] = reference.shape
    header['voxel_sizes'] = reference.header.get_zooms()[:3]
    header['voxel_to_rasmm'] = reference.affine
    header['voxel_order'] = ''.join(nib.aff2axcodes(reference.affine)).encode()
    transform = get_affine_rasmm_to_trackvis(header)
    count = 0
    point_names = prop_names = None
    with open(path, 'wb') as f:
        f.write(header.tobytes())
        for item in generator():
            if point_names is None:
                point_names = sorted(item.data_for_points)
                prop_names = sorted(item.data_for_streamline)
                if len(point_names) > 10 or len(prop_names) > 10:
                    raise ValueError('Too many named TRK metadata fields')
                for names, values, field in [(point_names, item.data_for_points, 'scalar_name'), (prop_names, item.data_for_streamline, 'property_name')]:
                    for i, name in enumerate(names):
                        header[field][i] = encode_value_in_name(np.asarray(values[name]).shape[-1], name)
                header['nb_scalars_per_point'] = sum(np.asarray(item.data_for_points[n]).shape[-1] for n in point_names)
                header['nb_properties_per_streamline'] = sum(np.asarray(item.data_for_streamline[n]).size for n in prop_names)
            points = nib.affines.apply_affine(transform, item.streamline)
            arrays = [points] + [np.asarray(item.data_for_points[n]) for n in point_names]
            if any(len(a) != len(points) for a in arrays):
                raise ValueError('Per-point metadata length mismatch')
            f.write(struct.pack('<i', len(points)))
            f.write(np.concatenate(arrays, axis=1).astype('<f4').tobytes())
            for name in prop_names:
                f.write(np.asarray(item.data_for_streamline[name], dtype='<f4').tobytes())
            count += 1
        header['nb_streamlines'] = count
        f.seek(0)
        f.write(header.tobytes())
