from app.utils import utils


def test_allowed_audio_types_are_defined():
    assert "mp3" in utils.ALLOWED_AUDIO_TYPES
    assert "wav" in utils.ALLOWED_AUDIO_TYPES
