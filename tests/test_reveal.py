import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from gardens.backgrounds import full_base
from gardens.reveal import moving_unnamed, reveal_pose, target_evidence


def state(x):
    return dict(matrix=(1,0,0,1,x,0),effects=[],alpha=1,mask=None,color=None,depth=0)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tile=Image.new('RGBA',(16,16),'red')
        self.element=dict(pivot=(0,0),scale=1)

    def test_cover_uses_a_real_frame_and_rejects_actions(self):
        timeline=SimpleNamespace(frame_count=3,objects={5:{'type':0}},actions={},masks=set(),
                                 state_at=lambda n:{5:state((0,4,16)[n-1])})
        args=(timeline,None,(1,0,0,1,20,30),self.tile.getchannel('A'),(20,30))
        with patch('gardens.render.sprite_for',return_value=(self.tile,self.element,{})):
            self.assertEqual(reveal_pose(*args)['frame'],3)
            timeline.actions={1:['stop']}
            self.assertIsNone(reveal_pose(*args))
            timeline.actions={}
            timeline.state_at=lambda n:{5:state(0)}
            self.assertIsNone(reveal_pose(*args))

    def test_native_base_requires_full_coverage_and_no_name(self):
        entry=(1,state(0),self.tile,self.element)
        self.assertTrue(full_base(entry,{},self.tile.size))
        self.assertFalse(full_base(entry,{1:'item'},self.tile.size))
        self.assertFalse(full_base(entry,{},(32,32)))
        self.tile.putpixel((0,0),(0,0,0,0))
        self.assertFalse(full_base(entry,{},self.tile.size))

    def test_diagnostic_preserves_named_stationary_and_manager_objects(self):
        base={i:dict(state(0),object_id=i) for i in range(4)}
        tl=SimpleNamespace(names={2:'anim'},masks=set(),objects={i:{'type':0} for i in base},
                           state_at=lambda n:base,frames={1:list(base.values()),
                           2:[dict(state(10),object_id=i) for i in (1,2,3)]})
        self.assertEqual(moving_unnamed(tl,base,{3}),[1])

    def test_offstage_evidence_does_not_move_clue_into_stage(self):
        row=dict(kind='hidden_object',label='Test',status='rendered',encoded_bounds=[-20,0,-4,16])
        with tempfile.TemporaryDirectory() as tmp:
            result=target_evidence([(5,state(-20),self.tile,self.element)],{5:row},(16,16),Path(tmp))
            self.assertEqual(result, [])
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_offstage_requires_proven_disjoint_bounds(self):
        from gardens.reveal import outside_stage
        for box in [(-3,0,0,4),(0,-3,4,0),(16,0,20,4),(0,16,4,20)]:
            self.assertTrue(outside_stage(box,(16,16)))
        for box in [None,(-3,0,1,4),(15,15,20,20),(20,0,20,4),(20,0,float('inf'),4)]:
            self.assertFalse(outside_stage(box,(16,16)))
