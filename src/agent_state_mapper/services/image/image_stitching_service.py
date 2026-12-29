from io import BytesIO
from PIL import Image
from contextlib import ExitStack

from ...models.image import ImageSegment


class ImageStitchingService:

    def stitch_vertical(self, segments: list[ImageSegment]) -> bytes:
        images: list[Image.Image] = []
        width: int | None = None
        total_height: int = 0

        self._validate_segments(segments)
        with ExitStack() as stack:
            for segment in segments:

                image = self._load_image(segment.image)
                stack.callback(image.close)
                if width is None:
                    width = image.width
                elif width != image.width:
                    raise ValueError(
                        f"Image has a width: {image.width} doesnt match stitched image's width: {width}"
                    )

                if segment.offset_y > total_height:
                    raise ValueError(
                        f"Image has an offset {segment.offset_y} greater than {total_height} stitched image total height. Gap detected."
                    )

                total_height = max(total_height, segment.offset_y + image.height)
                images.append(image)

            canvas = Image.new("RGBA", (width, total_height))
            stack.callback(canvas.close)
            for image, segment in zip(images, segments, strict=True):
                canvas.paste(image, (0, segment.offset_y))

            with BytesIO() as buffer:
                canvas.save(buffer, format="PNG")
                return buffer.getvalue()

    def _validate_segments(self, segments: list[ImageSegment]) -> None:
        if not segments:
            raise ValueError("No ImageSegments were passed.")

        last_offset = 0
        for idx, segment in enumerate(segments):
            if not isinstance(segment, ImageSegment):
                raise TypeError(
                    f"Image Segment {idx}: passed as type {type(segment)}. Image segments must be ImageSegments"
                )
            if not segment.image:
                raise ValueError(f"Image segment {idx}: contains no data.")

            if idx == 0:
                if segment.offset_y != 0:
                    raise ValueError(
                        f"Image Segment {idx}: passed with a offset no equal to 0."
                    )
            else:
                if segment.offset_y <= last_offset:
                    raise ValueError(
                        f"Image Segment {idx} has offset less than previous ImageSegement offset"
                    )
                last_offset = segment.offset_y

    def _load_image(self, image_data: bytes) -> Image.Image:
        try:
            with BytesIO(image_data) as buffer:
                image = Image.open(buffer)
                image.load()
                return image
        except OSError as e:
            raise ValueError("Unable to decode image data.") from e
