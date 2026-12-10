from pathlib import Path
import numpy as np
import pytest
from scripts.render_webmasters_film import WIDTH,HEIGHT,smoothstep,ease_in_out,composite,discover_assets

def test_canvas_aspect_ratio_is_four_by_five():
    assert (WIDTH,HEIGHT)==(1080,1350)
    assert WIDTH/HEIGHT==4/5

def test_smoothstep_is_monotonic_bounded():
    values=[smoothstep(0,1,x/100) for x in range(101)]
    assert values[0]==0 and values[-1]==1
    assert values==sorted(values)
    assert all(0<=x<=1 for x in values)

def test_ease_in_out_endpoints():
    assert ease_in_out(0)==0
    assert ease_in_out(1)==1
    assert ease_in_out(.5)==pytest.approx(.5)

def test_alpha_composite_clips_edges():
    dst=np.zeros((5,5,3),np.uint8)
    src=np.full((4,4,3),200,np.uint8)
    alpha=np.ones((4,4),np.float32)
    composite(dst,src,alpha,-2,3)
    assert np.all(dst[3:,:2]==200)
    assert np.all(dst[:3]==0)
    assert np.all(dst[3:,2:]==0)

def test_discovery_ignores_test_marker(tmp_path:Path):
    (tmp_path/"0_Abstract_Background_1280x720 (1).mp4").write_bytes(b"video")
    (tmp_path/"0_Graph_Line_1280x720.mp4").write_bytes(b"video")
    (tmp_path/"WhatsApp Image 2026-12-10 at 10.13.15.jpeg").write_bytes(b"jpeg")
    (tmp_path/"test").write_text("ignored")
    flyers,videos=discover_assets(tmp_path)
    assert len(videos)==2 and len(flyers)==1
    assert flyers[0].suffix==".jpeg"

def test_missing_video_is_hard_error(tmp_path:Path):
    with pytest.raises(FileNotFoundError):
        discover_assets(tmp_path)
