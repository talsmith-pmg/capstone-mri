"""Renderer geometry regression tests; creates no windows or GPU renderer."""
import unittest
try:
    import numpy as np
    from capstone_mri.app.preview import streamline_actor, image_slices, direction_colors
    import fury
except ImportError as error:
    raise unittest.SkipTest('Install the app extra') from error


class PreviewGeometry(unittest.TestCase):
    def test_world_lines_are_not_translated_twice(self):
        points=np.array([[10.,20.,30.],[11.,22.,33.]],dtype=np.float32)
        obj=streamline_actor([points],1.5)
        np.testing.assert_allclose(obj.local.position,[0,0,0])
        np.testing.assert_allclose(obj.geometry.positions.data,points)
        np.testing.assert_allclose(obj.world.matrix,np.eye(4))

    def test_direction_colors_axes_and_reversal(self):
        for axis in range(3):
            p=np.zeros((3,3));p[:,axis]=[0,1,3]
            expected=np.tile(np.eye(3)[axis],(3,1))
            np.testing.assert_allclose(direction_colors(p),expected)
            np.testing.assert_allclose(direction_colors(p[::-1]),expected)
        curve=np.array([[1.,2,3],[2,2,3],[2,3,3],[2,3,5]])
        c=direction_colors(curve)
        np.testing.assert_allclose(c,direction_colors(curve[::-1])[::-1])
        np.testing.assert_allclose(c[1],[2**-.5,2**-.5,0],atol=1e-6)
        self.assertGreater(len(np.unique(c,axis=0)),1)

    def test_repeated_vertices_produce_finite_colors(self):
        p=np.array([[0.,0,0],[0,0,0],[1,0,0],[1,0,0]])
        c=direction_colors(p)
        self.assertTrue(np.isfinite(c).all())
        np.testing.assert_allclose(direction_colors(np.zeros((3,3))),.55)

    def test_actor_receives_local_vertex_colors(self):
        p=np.array([[0.,0,0],[1,0,0],[1,1,0]])
        obj=streamline_actor([p,p+10],1.5)
        colors=obj.geometry.colors.data
        np.testing.assert_allclose(colors[:3,:3],direction_colors(p))
        np.testing.assert_allclose(colors[4:,:3],direction_colors(p))

    def test_slice_indices_survive_reflected_translated_affine(self):
        affine=np.diag([-1.,2.,1.,1.]);affine[:3,3]=[110.,-109.,-39.5]
        group=image_slices(np.zeros((10,12,8),dtype=np.float32),affine,(3,6,4))
        for axis,child in enumerate(group.children):
            local_plane=np.zeros(4);local_plane[axis]=-1;local_plane[3]=[3,6,4][axis]+1e-3
            expected=np.linalg.inv(affine).T@local_plane;expected/=np.linalg.norm(expected[:3])
            np.testing.assert_allclose(child.material.plane,expected,atol=1e-5)
            np.testing.assert_allclose(child.world.matrix,affine)
