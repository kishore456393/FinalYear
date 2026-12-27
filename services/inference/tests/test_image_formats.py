from secrets import token_urlsafe
from unittest.mock import patch

import cv2
import numpy as np
import pytest
from PIL import Image
from worker.config import Settings
from worker.vision import decode_image


@pytest.mark.parametrize("suffix", [".png", ".jpg", ".tiff"])
def test_upload_decoder_allowlist(suffix: str) -> None:
    config = Settings(
        inference_service_token=token_urlsafe(32), api_service_token=token_urlsafe(32)
    )
    ok, data = cv2.imencode(suffix, np.zeros((16, 16, 3), dtype=np.uint8))
    assert ok
    with patch.object(Image, "open", wraps=Image.open) as decoder:
        if suffix == ".tiff":
            with pytest.raises((ValueError, OSError)):
                decode_image(data.tobytes(), config)
        else:
            assert decode_image(data.tobytes(), config).shape == (16, 16, 3)
        assert set(decoder.call_args.kwargs["formats"]) == {"JPEG", "PNG"}
