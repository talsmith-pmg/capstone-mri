"""Offscreen-only FURY previews, never a desktop window."""
import numpy as np
from ..experiments.engine import prepare, sample
from ..tractography.selection import select_streamlines


def direction_colors(points):
    """Local unoriented RAS-mm tangent colours: R=LR, G=AP, B=SI.

    Blend absolute adjacent segment directions at vertices so reversing a
    streamline preserves its colours, including at hairpins/repeated points.
    """
    points = np.asarray(points, dtype=float)
    if len(points) < 2:
        return np.full((len(points), 3), .55, dtype=np.float32)
    segments = np.abs(np.diff(points, axis=0))
    lengths = np.linalg.norm(segments, axis=1, keepdims=True)
    unit = np.divide(segments, lengths, out=np.zeros_like(segments), where=lengths > 1e-12)
    colors = np.empty_like(points)
    colors[0], colors[-1] = unit[0], unit[-1]
    colors[1:-1] = unit[:-1] + unit[1:]
    norms = np.linalg.norm(colors, axis=1, keepdims=True)
    colors = np.divide(colors, norms, out=np.full_like(colors, .55), where=norms > 1e-12)
    return colors.astype(np.float32)


def streamline_actor(lines, width):
    """FURY 2 line buffers already contain world coordinates."""
    from fury import actor
    colors = np.concatenate([direction_colors(line) for line in lines])
    obj = actor.line(lines, colors=colors, enable_picking=False)
    # FURY 2.0 also translates its actor by the first vertex. Remove that
    # duplicate translation; never compensate by changing scientific points.
    obj.local.position = (0, 0, 0)
    obj.material.thickness = float(np.clip(width, .5, 5))
    return obj


def image_slices(data, affine, slices, **options):
    """Transform both image geometry and requested slice planes to world."""
    from fury import actor
    obj = actor.data_slicer(data, initial_slices=slices, **options)
    # volume_slicer resets local plane indices to world-space bounds after
    # applying an affine. That fails for translated/reflected MRI grids.
    inverse_transpose = np.linalg.inv(affine).T
    planes = [np.array(child.material.plane, dtype=float) for child in obj.children]
    actor.apply_affine_to_group(obj, affine)
    # pygfx VolumeSliceMaterial planes are in WORLD space, not image space.
    # Transform the equation as well as the texture geometry (including flips).
    for child, plane in zip(obj.children, planes):
        world_plane = inverse_transpose @ plane
        world_plane /= np.linalg.norm(world_plane[:3])
        child.material.plane = tuple(world_plane)
    return obj


def mask_surface(mask, affine, color, opacity):
    """Bounded display-only voxel pooling; never alters scientific masks."""
    from fury import actor
    if not np.isfinite(opacity) or not 0 <= opacity <= 1:
        raise ValueError('Opacity must be between 0 and 1')
    if opacity == 0 or not np.any(mask):
        return None
    step = max(1, int(np.ceil(max(mask.shape) / 80)))
    shape = np.asarray(mask.shape)
    padded_shape = ((shape + step - 1) // step) * step
    padded = np.pad(mask, [(0, int(b-a)) for a,b in zip(shape, padded_shape)])
    sx,sy,sz = padded_shape // step
    pooled = padded.reshape(sx,step,sy,step,sz,step).any(axis=(1,3,5))
    data = np.pad(pooled.astype(np.uint8), 1)
    scale = np.diag([step, step, step, 1.]).astype(float)
    scale[:3,3] = -step - .5  # voxel-mesh corners to NIfTI voxel-centre coordinates
    obj = actor.contour_from_roi(data, affine=affine @ scale, color=color, opacity=opacity)
    for child in obj.children:
        child.material.depth_write = False
        child.material.side = 'both'
    return obj


def opacity_value(camera, key, default):
    value = float(camera.get(key, default))
    if not np.isfinite(value) or not 0 <= value <= 1:
        raise ValueError('Opacity must be between 0 and 1')
    return value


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
        scene.add(streamline_actor(display, camera.get('line_width', 1.5)))
    slices = None
    brain_visible = False
    from ..imaging import region_mask
    if camera.get('show_brain', True) and recipe.get('brain_mask'):
        control.check('Preparing 3D brain surface')
        brain = region_mask({'path': recipe['brain_mask']}, ref)
        mesh = mask_surface(brain, ref.affine, (.78, .82, .87), opacity_value(camera, 'brain_opacity', .18))
        if mesh is not None:
            scene.add(mesh)
            brain_visible = True
    if camera.get('show_slices', True):
        control.check('Preparing MRI slice preview')
        data = np.asarray(ref.dataobj, dtype=np.float32)
        if not np.isfinite(data).all():
            raise ValueError('Reference contains nonfinite intensities')
        slices = tuple(int(np.clip(camera.get(axis, size // 2), 0, size - 1)) for axis, size in zip(('slice_x', 'slice_y', 'slice_z'), ref.shape))
        scene.add(image_slices(data, ref.affine, slices, opacity=opacity_value(camera, 'slice_opacity', .35)))
    mask_settings = camera.get('mask_opacities', {})
    if not isinstance(mask_settings, dict):
        raise ValueError('Mask opacities must be a named object')
    palette = [(1, .35, .25), (.3, .65, 1), (.95, .7, .2), (.7, .35, .9)]
    rendered_masks = {}
    if camera.get('show_masks', True):
        for i, (name, mask) in enumerate(masks.items()):
            control.check('Preparing 3D mask surface', i)
            default = .55 if recipe['regions'][name].get('derived_from') else .05
            opacity = opacity_value(mask_settings, name, default)
            mesh = mask_surface(mask, ref.affine, palette[i % len(palette)], opacity)
            if mesh is not None:
                scene.add(mesh)
            rendered_masks[name] = opacity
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
            'display_points': sum(map(len, display)), 'shape': list(ref.shape), 'slices': list(slices) if slices else None, 'renderer': 'FURY 2.0.0 offscreen',
            'color_mode': 'local_direction_ras_rgb',
            'brain_surface': brain_visible, 'mask_opacities': rendered_masks,
            'surface_notice': 'Simplified display surfaces only; input masks are unchanged.' if recipe.get('brain_mask') else 'Add a brain surface mask to show a 3D brain outline.',
            'notice': 'Sample preview only. Colours encode orientation, not signal flow. Full-run counts may differ.'}
