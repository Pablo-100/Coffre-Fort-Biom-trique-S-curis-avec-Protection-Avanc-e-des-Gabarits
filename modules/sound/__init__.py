"""Module son: capture et verification de locuteur SpeechBrain."""

from .embedder import VoiceEmbedder
from .recorder import SoundRecorder
from .verifier import SpeakerVerifier

__all__ = [
    "SoundRecorder",
    "VoiceEmbedder",
    "SpeakerVerifier",
]
