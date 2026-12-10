from pathlib import Path
import wave
import numpy as np
import pytest
from scripts.render_webmasters_film import HEIGHT, WIDTH, alpha_composite, discover_assets, ease_in_out, flyer_layer, lens_warp, smoothstep, synthesize_score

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

def test_flyer_layer_preserves_alpha_and_surface_geometry():
    image = np.full((400, 320, 3), 127, np.uint8)
    card, alpha = flyer_layer(image, 1.0, 0.0, 0.0)
    assert card.shape[:2] == alpha.shape
    assert card.shape[2] == 3
    assert alpha.max() > 0.99
    assert alpha.min() == 0.0

def test_lens_warp_keeps_dimensions_and_changes_edges():
    image = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
    image[:, :, 0] = np.tile(np.arange(WIDTH, dtype=np.uint8), (HEIGHT, 1))
    warped = lens_warp(image, 0.8, 0.8)
    assert warped.shape == image.shape
    assert warped.dtype == np.uint8
    assert np.any(warped != image)

def test_synthesized_score_is_exactly_twenty_seconds(tmp_path: Path):
    output = tmp_path / "score.wav"
    synthesize_score(output)
    with wave.open(str(output), "rb") as audio:
        assert audio.getnchannels() == 1
        assert audio.getframerate() == 48000
        assert audio.getnframes() == 20 * 48000
        assert audio.getsampwidth() == 2
