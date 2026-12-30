"""Move particles tick by tick, in the order of the game's own particles (SPEC-040)."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from texture_gen.domain.particle import Emitter, ParticleMotion

type Floats = NDArray[np.float64]

GRAVITY = 0.04
"""Blocks per tick, every tick, that gravity 1 takes from the speed, as in the game."""
MAX_TICKS = 100
"""Longest preview: 5 seconds."""
_EMITTING = 60
"""Ticks an effect that goes on keeps making particles in the preview."""


@dataclass(frozen=True, eq=False)
class Snapshot:
    """The particles alive in one tick, one entry each.

    Attributes:
        positions: ``(n, 3)``, in blocks from the center, y up.
        life: Share of the life lived, from 0 to 1.
        angles: Turn of the image, in degrees.
        frames: Index of the image shown.
    """

    positions: Floats
    life: Floats
    angles: Floats
    frames: NDArray[np.intp]

    def __len__(self) -> int:
        """How many are alive."""
        return len(self.life)


def curve(points: Sequence[tuple[float, float]], life: Floats) -> Floats:
    """The value of a curve along the life: straight lines between its points."""
    at, values = zip(*points, strict=True)
    return np.asarray(np.interp(life, at, values), dtype=np.float64)


def tint_at(motion: ParticleMotion, life: Floats) -> Floats:
    """What multiplies the image's red, green and blue, from 0 to 1, ``(n, 3)``."""
    if not motion.tint:
        return np.ones((len(life), 3))
    at = [share for share, _ in motion.tint]
    colors = np.array([color.rgba[:3] for _, color in motion.tint], dtype=np.float64) / 255
    return np.stack([np.interp(life, at, colors[:, c]) for c in range(3)], axis=1)


def _unit(vectors: Floats) -> Floats:
    length = np.linalg.norm(vectors, axis=1, keepdims=True)
    return np.asarray(vectors / np.where(length > 0, length, 1))


def _any_direction(rng: np.random.Generator, count: int) -> Floats:
    height, turn = rng.uniform(-1, 1, count), rng.uniform(0, 2 * math.pi, count)
    flat = np.sqrt(1 - height**2)
    return np.stack([flat * np.cos(turn), height, flat * np.sin(turn)], axis=1)


def _born(emitter: Emitter, rng: np.random.Generator) -> Floats:
    """Where the particles of a burst start."""
    count, half = emitter.count, np.array(emitter.size) / 2
    match emitter.shape:
        case "point":
            return np.zeros((count, 3))
        case "sphere":
            return _any_direction(rng, count) * half
        case "ring":
            turn = rng.uniform(0, 2 * math.pi, count)
            return np.stack([np.cos(turn), np.zeros(count), np.sin(turn)], axis=1) * half
        case "box":
            return rng.uniform(-1, 1, (count, 3)) * half
        case "line":
            return rng.uniform(-1, 1, (count, 1)) * half


def _directions(motion: ParticleMotion, start: Floats, rng: np.random.Generator) -> Floats:
    count = len(start)
    if motion.direction == "given" and motion.velocity is not None:
        way = np.tile(_unit(np.array([motion.velocity])), (count, 1))
    elif motion.direction == "up":
        way = np.tile([0.0, 1.0, 0.0], (count, 1))
    else:
        centered = np.linalg.norm(start, axis=1, keepdims=True) == 0
        way = np.where(centered, _any_direction(rng, count), _unit(start))
        way = way if motion.direction == "outward" else -way
    if motion.spread == 0:
        return way
    # A tilt towards any side, up to 'spread' degrees.
    aside = _unit(np.cross(way, _any_direction(rng, count)))
    tilt = np.radians(rng.uniform(0, motion.spread, (count, 1)))
    return np.asarray(way * np.cos(tilt) + aside * np.sin(tilt))


def _speeds(motion: ParticleMotion, count: int, rng: np.random.Generator) -> Floats:
    if motion.velocity is not None:
        return np.full((count, 1), float(np.linalg.norm(motion.velocity)))
    return rng.uniform(*motion.speed, (count, 1))


def _swirled(vectors: Floats, degrees: float) -> Floats:
    if degrees == 0:
        return vectors
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.asarray(vectors @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]).T)


def _shown(motion: ParticleMotion, age: int, lives: Floats, picked: Floats, frames: int) -> Floats:
    """The image each particle shows at this age."""
    match motion.frames:
        case "age":
            return np.minimum(age * frames // lives, frames - 1)
        case "random":
            return np.floor(picked * frames)
        case "loop":
            return np.full(len(lives), float(age // motion.frame_ticks % frames))


def _burst(motion: ParticleMotion, frames: int, rng: np.random.Generator) -> list[Snapshot]:
    """The particles born together, tick by tick until the last one is gone."""
    positions = _born(motion.emitter, rng)
    count = len(positions)
    speed = _directions(motion, positions, rng) * _speeds(motion, count, rng)
    lives = rng.integers(motion.lifetime[0], motion.lifetime[1] + 1, count).astype(np.float64)
    spin, picked = rng.uniform(*motion.spin, count), rng.uniform(0, 1, count)
    out = []
    for age in range(int(lives.max())):
        alive = lives > age
        shown = _shown(motion, age, lives, picked, frames)[alive].astype(np.intp)
        life = age / np.maximum(lives - 1, 1)
        out.append(Snapshot(positions[alive], life[alive], (spin * age)[alive], shown))
        speed = speed - np.array([0.0, GRAVITY * motion.gravity, 0.0])
        positions = _swirled(positions + speed, motion.swirl)
        speed = _swirled(speed, motion.swirl) * motion.drag
    return out


def _joined(parts: Sequence[Snapshot]) -> Snapshot:
    names = ("positions", "life", "angles", "frames")
    return Snapshot(*(np.concatenate([getattr(part, name) for part in parts]) for name in names))


def play(motion: ParticleMotion, frames: int = 1, seed: int = 0) -> list[Snapshot]:
    """The whole effect, one snapshot per tick, up to :data:`MAX_TICKS`.

    Args:
        motion: How the particles move.
        frames: How many images they have.
        seed: The same one gives the same effect.
    """
    rng = np.random.default_rng(seed)
    every = motion.emitter.every
    starts = range(0, _EMITTING, every) if every is not None else (0,)
    alive: dict[int, list[Snapshot]] = {}
    for start in starts:
        for age, snapshot in enumerate(_burst(motion, frames, rng)):
            alive.setdefault(start + age, []).append(snapshot)
    nothing = Snapshot(np.zeros((0, 3)), np.zeros(0), np.zeros(0), np.zeros(0, dtype=np.intp))
    last = min(max(alive) + 1, MAX_TICKS)
    return [_joined(alive.get(tick) or [nothing]) for tick in range(last)]


def most_alive(motion: ParticleMotion) -> int:
    """Most particles one emitter keeps alive at the same time."""
    emitter = motion.emitter
    if emitter.every is None:
        return emitter.count
    return emitter.count * math.ceil(motion.lifetime[1] / emitter.every)
