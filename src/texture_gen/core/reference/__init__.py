"""Reference image as a guide (SPEC-019): color groups, fitting, distance and the analysis sheet.

Pure (NumPy only).
"""

from texture_gen.core.reference.clusters import (
    BACKGROUND,
    Clusters,
    cluster_colors,
    fit_labels,
    reference_distance,
)
from texture_gen.core.reference.sheet import analysis_sheet, fit_display, group_map

__all__ = [
    "BACKGROUND",
    "Clusters",
    "analysis_sheet",
    "cluster_colors",
    "fit_display",
    "fit_labels",
    "group_map",
    "reference_distance",
]
