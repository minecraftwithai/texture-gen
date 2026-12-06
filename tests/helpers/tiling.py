"""Provisional tiling metric for SPEC-007 CA3, until SPEC-008 defines ``tiling_score``.

``min(1, mean ΔE_OK between interior neighbors / mean ΔE_OK across the wrap seams)``: a texture
whose seams look like any other pair of neighbors scores 1; a visible seam scores lower.
"""

import numpy as np

from texture_gen.core.color.oklab import delta_e, srgb_to_oklab

SEAMLESS_THRESHOLD = 0.9  # same as NOT_SEAMLESS in SPEC-008
_EPS = 1e-6


def provisional_tiling_score(img: np.ndarray) -> float:
    lab = srgb_to_oklab(img[..., :3])
    interior = np.concatenate(
        [delta_e(lab[:, 1:], lab[:, :-1]).ravel(), delta_e(lab[1:], lab[:-1]).ravel()]
    )
    seams = np.concatenate([delta_e(lab[:, 0], lab[:, -1]), delta_e(lab[0], lab[-1])])
    seam_mean = float(seams.mean())
    if seam_mean < _EPS:
        return 1.0
    return min(1.0, float(interior.mean()) / seam_mean)
