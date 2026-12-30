"""Every validation threshold in one place (SPEC-008 CA5). Each constant has its docstring."""

MAX_ORPHANS = 0
"""ORPHANS: more orphan pixels than this is reported."""

ENTITY_MAX_COLORS = 96
"""TOO_MANY_COLORS (warning) for entities without ``post.max_colors``. Vanilla mob atlases stay
well below it; above it a recolor probably went wrong (SPEC-017, to calibrate with real mobs)."""

CONTRAST_MIN = 0.10
"""LOW_CONTRAST: OKLab lightness range below this. Neighbor tones of a preset differ 0.06-0.09."""

SEAMLESS_MIN = 0.9
"""NOT_SEAMLESS: blocks whose ``tiling_score`` is below this do not tile cleanly."""

TILING_SIGMAS = 2.0
"""``tiling_score``: a seam is normal up to mean + this many std devs of the interior lines."""

TRANSPARENT_PAIR_DELTA = 1.0
"""``tiling_score``: difference counted between an opaque and a transparent pixel (OKLab scale)."""

MAX_COMPONENTS = 1
"""FRAGMENTED: items with more 8-connected opaque pieces than this."""

COVERAGE_MIN = 0.15
"""TOO_SMALL: items whose opaque fraction is below this."""

COVERAGE_MAX = 0.85
"""TOO_LARGE: items whose opaque fraction is above this."""

SILHOUETTE_IOU_MIN = 0.75
"""SILHOUETTE_LOSS: IoU with the reference silhouette below this."""

REFERENCE_CELL_OPAQUE = 0.5
"""``silhouette_iou``: a reduced reference cell is opaque if at least this fraction of it is."""

MAX_REFERENCE_DISTANCE = 0.12
"""OFF_REFERENCE_COLORS: mean OKLab distance to the reference's color groups above this is
reported (SPEC-019). Ramps built from 'ref:N' colors stay well below it."""

FAINT_ALPHA = 26
"""FAINT_PIXELS: the game discards pixels below 10% of opacity."""
