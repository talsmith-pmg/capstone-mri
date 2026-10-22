"""Offscreen-only FURY previews, never a desktop window."""
import numpy as np
from ..experiments.engine import prepare, sample
from ..tractography.selection import select_streamlines


def render(recipe, camera, directory, control):
    from fury import actor, window
    from pygfx import PerspectiveCamera
    ref, masks, _ = prepare(recipe, control)
    lines = sample(recipe, directory.parent, control)
    inverse = np.linalg.inv(ref.affine)
    retained = []
    valid = 0
    for i, line in enumerate(lines):
        control.check('Filtering preview', i)
        ok, reason, *_ = select_streamlines(line, inverse, ref.shape, masks, recipe['selection'])
        valid += reason not in ('invalid_coordinates', 'outside_reference')
        if ok:
            retained.append(line)
    # Resample for display only; scientific output always keeps original points.
    per_line = max(2, 200000 // max(1, len(retained)))
    display = [s[np.unique(np.linspace(0, len(s) - 1, min(len(s), per_line)).astype(int))] for s in retained]
    scene = window.Scene(background=(.035, .05, .08, 1))
    if display:
        obj = actor.line(display, colors=(.2, .85, .78), enable_picking=False)
        obj.material.thickness = float(np.clip(camera.get('line_width', 1.5), .5, 5))
        scene.add(obj)
    if camera.get('show_slices', True):
        control.check('Preparing MRI slice preview')
        data = np.asarray(ref.dataobj, dtype=np.float32)
        if not np.isfinite(data).all():
            raise ValueError('Reference contains nonfinite intensities')
        slices = tuple(int(np.clip(camera.get(axis, size // 2), 0, size - 1)) for axis, size in zip(('slice_x', 'slice_y', 'slice_z'), ref.shape))
        scene.add(actor.volume_slicer(data, affine=ref.affine, opacity=.6, initial_slices=slices))
        palette = [(1, .35, .25), (.3, .65, 1), (.95, .7, .2), (.7, .35, .9)]
        for i, mask in enumerate(masks.values()):
            control.check('Preparing region overlays', i)
            # RGBA zero background prevents painting the entire slice black.
            rgba = np.zeros((*ref.shape, 4), dtype=np.float32)
            rgba[mask] = (*palette[i % len(palette)], .65)
            scene.add(actor.volume_slicer(rgba, affine=ref.affine, interpolation='nearest', initial_slices=slices))
    center = np.asarray(ref.affine @ np.r_[(np.asarray(ref.shape) - 1) / 2, 1])[:3]
    extent = max(np.asarray(ref.shape) * np.asarray(ref.header.get_zooms()[:3]))
    yaw, pitch = np.deg2rad([float(camera.get('yaw', -60)), float(np.clip(camera.get('pitch', 25), -85, 85))])
    zoom = float(np.clip(camera.get('zoom', 1), .5, 3))
    direction = np.array([np.cos(pitch) * np.cos(yaw), np.cos(pitch) * np.sin(yaw), np.sin(pitch)])
    view = PerspectiveCamera(45, 960 / 720)
    view.local.position = center + direction * max(extent, 1) * 2.5 / zoom
    view.look_at(center)
    control.check('Rendering FURY preview')
    manager = window.ShowManager(scene=scene, camera=view, window_type='offscreen', size=(960, 720), pixel_ratio=1)
    manager.render()
    manager.window.draw()
    manager.snapshot(fname=str(directory / 'preview.png'))
    manager.window.close()
    return {'sampled': len(lines), 'valid_sampled': valid, 'retained_sampled': len(retained),
            'display_points': sum(map(len, display)), 'shape': list(ref.shape), 'renderer': 'FURY 2.0.0 offscreen',
            'notice': 'Sample preview only. Full-run counts may differ.'}
