from pathlib import Path
import numpy as np
import pytest
from scripts.render_webmasters_film import HEIGHT, WIDTH, alpha_composite, discover_assets, ease_in_out, smoothstep

def test_canvas_is_four_by_five():
    assert (WIDTH, HEIGHT) == (1080, 1350)
    assert WIDTH / HEIGHT == 4 / 5

def test_smoothstep_is_monotonic_and_bounded():
    values = [smoothstep(0, 1, value / 100) for value in range(101)]
    assert values[0] == 0 and values[-1] == 1
    assert values == sorted(values)
    assert all(0 <= value <= 1 for value in values)

def test_ease_curve_endpoints_and_midpoint():
    assert ease_in_out(0) == 0
    assert ease_in_out(1) == 1
    assert ease_in_out(.5) == pytest.approx(.5)

def test_alpha_composite_clips_canvas_edges():
    destination = np.zeros((5, 5, 3), np.uint8)
    source = np.full((4, 4, 3), 200, np.uint8)
    alpha = np.ones((4, 4), np.float32)
    alpha_composite(destination, source, alpha, -2, 3)
    assert np.all(destination[3:, :2] == 200)
    assert np.all(destination[:3] == 0)
    assert np.all(destination[3:, 2:] == 0)

def test_discovery_ignores_non_image_test_marker(tmp_path: Path):
    (tmp_path / "0_Abstract_Background_1280x720 (1).mp4").write_bytes(b"video")
    (tmp_path / "0_Graph_Line_1280x720.mp4").write_bytes(b"video")
    (tmp_path / "WhatsApp Image 2026-12-10 at 10.13.15.jpeg").write_bytes(b"jpeg")
    (tmp_path / "test").write_text("ignored")
    flyers, videos = discover_assets(tmp_path)
    assert len(videos) == 2 and len(flyers) == 1
    assert flyers[0].suffix == ".jpeg"

def test_missing_background_is_fatal(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="Required background"):
        discover_assets(tmp_path)
