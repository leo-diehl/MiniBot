"""macOS built-in text recognition (Vision framework), used only to label samples.

Tiny pixel fonts are upscaled first: Vision is tuned for text of normal size.
"""

import io

from PIL import Image


def recognize_number(image, zoom=8):
    """Return the digits Vision reads in the image, or None if it reads nothing."""
    import Vision
    from Foundation import NSData

    big = image.convert("RGB").resize((image.width * zoom, image.height * zoom), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    big.save(buffer, "PNG")
    data = NSData.dataWithBytes_length_(buffer.getvalue(), len(buffer.getvalue()))
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setUsesLanguageCorrection_(False)
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, None)
    handler.performRequests_error_([request], None)
    text = "".join(result.topCandidates_(1)[0].string() for result in (request.results() or []))
    digits = "".join(ch for ch in text if ch.isdigit())
    return digits or None
