"""Core layer: pure image algorithms (`RGBAImage` in, `RGBAImage` out).

No I/O, no global state and no `print`. Randomness only through a `numpy.random.Generator`
derived from `spec.seed`. May import `domain`, NumPy, SciPy and Pillow.
"""
