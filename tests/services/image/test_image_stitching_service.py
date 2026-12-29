from io import BytesIO
from unittest.mock import Mock

import pytest
from PIL import Image

from agent_state_mapper.models.image import ImageSegment
from agent_state_mapper.services.image.image_stitching_service import (
    ImageStitchingService,
)


@pytest.fixture
def service():
    return ImageStitchingService()


def segment(offset, height=4, color="red", *, width=3, mode="RGB"):
    with Image.new(mode, (width, height), color) as image, BytesIO() as buffer:
        image.save(buffer, format="PNG")
        return ImageSegment(buffer.getvalue(), offset)


@pytest.mark.parametrize(
    ("height", "offsets", "expected_height"),
    [
        (520, [0, 520, 1040, 1361], 1881),
        (525, [0, 142], 667),
        (4, [0, 4], 8),
    ],
    ids=["configuration", "triggers", "adjacent"],
)
def test_stitch_preserves_every_row_at_absolute_offsets(
    service, height, offsets, expected_height
):
    segments = [segment(y, height, (i, 0, 0)) for i, y in enumerate(offsets, start=1)]
    result = service.stitch_vertical(segments)

    with Image.open(BytesIO(result)) as stitched:
        assert stitched.format == "PNG"
        assert stitched.size == (3, expected_height)
        assert stitched.mode == "RGBA"
        for y in range(expected_height):
            # The last screenshot covering a row wins, including the final overlap.
            expected = sum(offset <= y for offset in offsets)
            for x in range(stitched.width):
                assert stitched.getpixel((x, y)) == (expected, 0, 0, 255)


def test_contained_segment_replaces_only_its_rows(service):
    result = service.stitch_vertical([segment(0, 6), segment(2, 2, "blue")])
    with Image.open(BytesIO(result)) as stitched:
        assert stitched.size == (3, 6)
        red, blue = (255, 0, 0, 255), (0, 0, 255, 255)
        assert [stitched.getpixel((0, y)) for y in range(6)] == [
            red,
            red,
            blue,
            blue,
            red,
            red,
        ]


def test_single_segment_preserves_alpha(service):
    color = (10, 20, 30, 128)
    result = service.stitch_vertical([segment(0, color=color, mode="RGBA")])
    with Image.open(BytesIO(result)) as stitched:
        assert stitched.getpixel((2, 3)) == color


@pytest.mark.parametrize(
    ("segments", "expected_error"),
    [
        pytest.param([], ValueError, id="empty-list"),
        pytest.param([object()], TypeError, id="wrong-type"),
        pytest.param([ImageSegment(b"", 0)], ValueError, id="empty-data"),
        pytest.param([segment(1)], ValueError, id="nonzero-start"),
        pytest.param([segment(0), segment(0)], ValueError, id="duplicate"),
        pytest.param([segment(0), segment(3), segment(2)], ValueError, id="decreasing"),
    ],
)
def test_invalid_segments_fail_before_decoding(
    service, segments, expected_error, monkeypatch
):
    load = Mock()
    monkeypatch.setattr(service, "_load_image", load)
    with pytest.raises(expected_error):
        service.stitch_vertical(segments)
    load.assert_not_called()


@pytest.fixture
def loaded(service, monkeypatch):
    images = []
    load = service._load_image

    def track(data):
        image = load(data)
        images.append(image)
        return image

    monkeypatch.setattr(service, "_load_image", track)
    return images


def assert_closed(image):
    with pytest.raises(ValueError, match="closed"):
        image.getpixel((0, 0))


@pytest.mark.parametrize(
    "second", [segment(4, width=2), segment(5)], ids=["width", "gap"]
)
def test_invalid_geometry_closes_both_images(service, loaded, second):
    with pytest.raises(ValueError):
        service.stitch_vertical([segment(0), second])
    assert len(loaded) == 2
    for image in loaded:
        assert_closed(image)


@pytest.mark.parametrize(
    "data", [b"not an image", segment(0).image[:45]], ids=["invalid", "truncated"]
)
def test_decode_failure_chains_error_and_closes_prior_image(service, loaded, data):
    with pytest.raises(ValueError, match="decode") as error:
        service.stitch_vertical([segment(0), ImageSegment(data, 4)])
    assert isinstance(error.value.__cause__, OSError)
    assert len(loaded) == 1
    assert_closed(loaded[0])


@pytest.mark.parametrize("fail_save", [False, True], ids=["success", "save-error"])
def test_closes_canvas_and_sources(service, loaded, monkeypatch, fail_save):
    segments = [segment(0), segment(4)]
    canvas = Image.new("RGBA", (3, 8))
    monkeypatch.setattr(Image, "new", Mock(return_value=canvas))
    if fail_save:
        monkeypatch.setattr(canvas, "save", Mock(side_effect=OSError("write failed")))
        with pytest.raises(OSError, match="write failed"):
            service.stitch_vertical(segments)
    else:
        assert service.stitch_vertical(segments).startswith(b"\x89PNG")

    assert len(loaded) == 2
    for image in [canvas, *loaded]:
        assert_closed(image)
