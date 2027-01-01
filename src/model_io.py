"""Verify the exact bytes joblib will read, before allowing deserialization."""

import hashlib
import io
import os

import joblib

# models/selected.joblib from the independently checked v1.1.0 release manifest.
RELEASE_SHA256 = "bc52a53b386c1c3b0773a07ac1aa6aee4cda922f5b0fc1ebe53818cba4454f41"


def load_verified(path, expected):
    payload = path.read_bytes()
    sha = hashlib.sha256(payload).hexdigest()
    if sha != expected:
        raise ValueError(f"Untrusted model digest for {path.name}. Check the release or training log.")
    return joblib.load(io.BytesIO(payload)), sha


def load_selected(folder):
    # Only an explicit operator pin can replace the built-in release digest.
    expected = os.environ.get("FLIGHT_LAB_MODEL_SHA256", RELEASE_SHA256)
    return load_verified(folder / "selected.joblib", expected)


def save_trained(bundle, path):
    """Return the digest of in-process training output, independent of disk contents."""
    stream = io.BytesIO()
    joblib.dump(bundle, stream, compress=3)
    data = stream.getvalue()
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()
