"""Hireswoop's own line drawings, one for every tool in the catalogue. Drawn here, not copied from anyone.

Each drawing is a 64 by 64 picture in two colours: ink outlines and one orange part. `python art.py out_dir` writes them as files.
"""
from __future__ import annotations

import sys
from pathlib import Path

A = ' fill="#FF5A1F"'
N = ' fill="none"'


def P(d: str, a: int = 0, o: int = 0) -> str:
    return f'<path d="{d}"{A if a else N if o else ""}/>'


def R(x, y, w, h, r=2, a=0) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}"{A if a else ""}/>'


def C(x, y, r, a=0) -> str:
    return f'<circle cx="{x}" cy="{y}" r="{r}"{A if a else ""}/>'


def L(*p) -> str:
    return P("M" + "L".join(f"{p[i]} {p[i + 1]}" for i in range(0, len(p), 2)), o=1)


def wheel(x, y, r=5) -> str:
    return C(x, y, r) + C(x, y, 1)


def tracks(x, y, w, h=9) -> str:
    return R(x, y, w, h, h / 2) + C(x + h / 2, y + h / 2, 1.3) + C(x + w - h / 2, y + h / 2, 1.3)


def bolt(x, y) -> str:
    return P(f"M{x + 2} {y}l-5 8h4l-2 7 7-9h-4l2-6z", 1)


def svg(inner: str) -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="#fff" stroke="#0E1420" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round">{inner}</svg>')


# ---- shapes shared by several tools ----
def digger(size: int) -> str:
    w = 26 + size * 4
    cab = R(10, 26 - size * 2, 16 + size, 20 + size * 2, 2) + R(13, 29 - size * 2, 9, 8, 1) if size else L(11, 46, 11, 28, 25, 28, 25, 46) + L(15, 40, 21, 40)
    blade = L(w + 12, 46, w + 16, 55) if size == 2 else ""
    return (tracks(8, 46, w) + cab + P("M26 42L40 16l14 14", o=1) + P("M26 36L40 16", o=1) + P("M54 30l3 9h-10z", 1) + blade)


def dumper(tracked: bool, tall: bool) -> str:
    base = tracks(10, 46, 40) if tracked else wheel(18, 50, 6) + wheel(44, 50, 6)
    top = 18 if tall else 26
    return (P(f"M6 {top}h26l-5 {44 - top}H12z", 1) + R(34, 30, 18, 14, 2) + L(52, 30, 52, 20, 42, 20) + L(10, 44, 54, 44) + base)


def trailer(body: str) -> str:
    return body + L(8, 44, 48, 44) + L(48, 44, 60, 44) + C(60, 44, 1.5) + wheel(24, 48, 6)


def boom_base() -> str:
    return R(10, 42, 36, 8, 2) + wheel(18, 52, 4) + wheel(38, 52, 4)


def basket(x, y) -> str:
    return R(x, y, 12, 10, 1, 1) + L(x, y + 4, x + 12, y + 4)


def pump(body: str) -> str:
    return body + P("M14 40c-8 0-8 12 0 12", o=1) + P("M46 30c8 0 10-8 10-16", o=1)


def tripod(top: str, y: int = 30) -> str:
    return top + L(32, y, 32, 46) + L(32, 46, 20, 58) + L(32, 46, 44, 58) + L(32, 46, 32, 58)


def sander(disc: bool) -> str:
    return L(40, 8, 30, 36) + L(34, 8, 46, 8) + R(16, 36, 30, 12, 3, 1) + (C(31, 52, 4) if disc else R(18, 48, 26, 6, 3))


def welder(extra: str) -> str:
    return R(10, 24, 34, 28, 3) + L(18, 24, 18, 18, 36, 18, 36, 24) + C(20, 44, 2.5) + C(30, 44, 2.5) + L(16, 32, 38, 32) + extra


ART: dict[str, str] = {
    # diggers and excavators
    "micro-digger": digger(0),
    "mini-digger": digger(1),
    "midi-digger": digger(2),
    "digger-breaker-attachment": P("M22 8h20v14l-4 6H26l-4-6z", 1) + R(27, 28, 10, 14, 1) + P("M30 42h4l-2 16z") + L(14, 52, 20, 56) + L(50, 52, 44, 56),
    "post-hole-auger": L(18, 12, 46, 12) + R(26, 8, 12, 10, 2, 1) + L(32, 18, 32, 56) + P("M24 26l16 6M24 36l16 6M24 46l16 6", o=1) + L(18, 12, 18, 18) + L(46, 12, 46, 18),
    # dumpers
    "tracked-dumper": dumper(True, False),
    "skip-loading-dumper": dumper(False, True),
    "one-tonne-dumper": dumper(False, False),
    "three-tonne-dumper": P("M4 22h30l-6 22H10z", 1) + R(36, 26, 18, 18, 2) + L(54, 26, 54, 14, 40, 14, 40, 26) + L(8, 44, 56, 44) + wheel(18, 50, 7) + wheel(46, 50, 7),
    # compaction
    "wacker-plate": L(46, 8, 34, 36) + L(40, 8, 52, 8) + R(18, 28, 20, 14, 2, 1) + P("M10 50h40l4-8H14z"),
    "trench-rammer": L(22, 8, 42, 8) + L(32, 8, 32, 14) + R(24, 14, 16, 16, 2, 1) + P("M27 30h10l-2 16h-6z") + R(22, 46, 20, 8, 2),
    "pedestrian-roller": L(52, 10, 40, 34) + L(46, 10, 58, 10) + R(20, 26, 22, 14, 2, 1) + C(22, 46, 10) + C(22, 46, 2),
    "ride-on-roller": R(20, 26, 24, 14, 2, 1) + L(26, 26, 26, 14, 40, 14, 40, 26) + C(14, 46, 9) + C(14, 46, 2) + C(50, 46, 9) + C(50, 46, 2),
    # concrete and mixing
    "cement-mixer": P("M20 16l22-6 6 22-20 10z", 1) + L(42, 10, 48, 32) + L(30, 40, 26, 54) + L(30, 40, 40, 54) + wheel(24, 54, 4) + L(40, 54, 46, 54),
    "concrete-poker": R(8, 14, 18, 14, 2, 1) + L(12, 14, 12, 10, 22, 10, 22, 14) + P("M26 22c14 0 4 24 18 24", o=1) + R(42, 44, 6, 14, 3),
    "power-float": L(46, 6, 34, 30) + L(40, 6, 52, 6) + R(24, 26, 16, 12, 2, 1) + C(32, 46, 16) + L(32, 46, 20, 38) + L(32, 46, 44, 38) + L(32, 46, 32, 60),
    "paddle-mixer": L(18, 10, 46, 10) + R(26, 12, 12, 12, 2, 1) + L(32, 24, 32, 44) + P("M24 44h16l-3 12H27z") + L(18, 10, 18, 16) + L(46, 10, 46, 16),
    "floor-grinder": L(48, 6, 38, 30) + L(42, 6, 54, 6) + R(22, 26, 20, 14, 2, 1) + P("M12 52h40v-6a6 6 0 00-6-6H18a6 6 0 00-6 6z") + wheel(52, 52, 4),
    # breakers and drills
    "heavy-breaker": L(16, 10, 48, 10) + R(24, 10, 16, 26, 3, 1) + L(16, 10, 16, 16) + L(48, 10, 48, 16) + R(28, 36, 8, 8, 1) + P("M30 44h4l-2 14z"),
    "medium-breaker": R(14, 16, 26, 16, 3, 1) + P("M14 20H8v18h8V32", o=1) + R(40, 20, 8, 8, 1) + P("M48 22l12 2-12 2z"),
    "sds-drill": R(12, 18, 24, 14, 3, 1) + P("M18 32v16h10V32") + R(36, 21, 8, 8, 1) + L(44, 25, 58, 25) + L(48, 22, 50, 28) + L(52, 22, 54, 28),
    "core-drill": L(14, 56, 50, 56) + L(22, 56, 22, 8) + R(22, 16, 18, 14, 2, 1) + R(26, 30, 12, 20, 1) + L(26, 36, 38, 36) + L(40, 20, 48, 16),
    "magnetic-drill": R(14, 44, 36, 10, 2) + R(22, 12, 18, 22, 2, 1) + L(31, 34, 31, 44) + L(28, 38, 34, 38) + L(40, 18, 50, 14) + L(40, 24, 52, 24),
    # cutting and sawing
    "disc-cutter": C(40, 38, 16) + C(40, 38, 3) + R(8, 22, 26, 16, 3, 1) + P("M12 22c0-10 16-10 16 0", o=1),
    "tile-saw": R(8, 34, 48, 8, 2) + L(14, 42, 12, 56) + L(50, 42, 52, 56) + P("M20 34a12 12 0 0124 0z", 1) + C(32, 34, 2) + L(8, 30, 20, 30),
    "block-splitter": R(10, 46, 44, 8, 2) + L(16, 46, 16, 14, 48, 14, 48, 46) + R(22, 34, 20, 12, 1, 1) + P("M24 22h16l-8 10z") + L(48, 14, 58, 8),
    "floor-saw": L(8, 8, 18, 32) + L(4, 8, 14, 8) + R(16, 24, 26, 16, 2, 1) + C(46, 46, 10) + C(46, 46, 2) + wheel(20, 50, 5) + L(6, 56, 58, 56),
    "wall-chaser": R(10, 20, 30, 14, 3, 1) + P("M14 20c0-8 14-8 14 0", o=1) + P("M36 14a14 14 0 010 28", o=1) + P("M42 14a14 14 0 010 28", o=1) + L(36, 14, 42, 14) + L(36, 42, 42, 42),
    # towers and ladders
    "scaffold-tower": L(16, 56, 16, 10) + L(48, 56, 48, 10) + R(14, 24, 36, 4, 1, 1) + L(16, 10, 48, 10) + L(16, 40, 48, 40) + L(16, 40, 48, 28) + L(16, 56, 48, 44) + wheel(16, 57, 2) + wheel(48, 57, 2),
    "podium-steps": L(18, 56, 26, 28) + L(46, 56, 38, 28) + R(22, 26, 20, 4, 1, 1) + L(24, 26, 24, 10, 40, 10, 40, 26) + L(24, 18, 40, 18) + L(21, 46, 43, 46) + L(23, 37, 41, 37),
    "extension-ladder": L(20, 58, 32, 6) + L(32, 58, 44, 6) + L(22, 50, 34, 50) + L(24, 40, 36, 40) + L(27, 30, 39, 30) + L(29, 20, 41, 20) + L(31, 11, 43, 11),
    "roof-ladder": L(4, 54, 34, 18, 60, 50) + L(9, 42, 33, 13) + L(15, 47, 39, 18) + P("M33 13c4-6 12-3 11 5", o=1) + "".join(L(9 + 24 * t, 42 - 29 * t, 15 + 24 * t, 47 - 29 * t) for t in (.15, .38, .61, .84)) + R(44, 40, 8, 8, 1, 1),
    "stair-tower": L(14, 56, 14, 10) + L(50, 56, 50, 10) + L(14, 10, 50, 10) + R(12, 22, 40, 4, 1, 1) + P("M18 56v-6h8v-6h8v-6h8v-6h6", o=1),
    # powered access
    "scissor-lift": R(10, 46, 44, 8, 2) + wheel(18, 56, 3) + wheel(46, 56, 3) + L(14, 46, 50, 34) + L(50, 46, 14, 34) + L(14, 34, 50, 22) + L(50, 34, 14, 22) + R(10, 10, 44, 12, 1, 1) + L(10, 16, 54, 16),
    "cherry-picker": boom_base() + P("M36 42L20 22l24-8", o=1) + basket(42, 6),
    "tracked-spider-lift": tracks(18, 46, 28) + L(22, 46, 8, 58) + L(42, 46, 56, 58) + P("M32 46L22 24l22-10", o=1) + basket(42, 6),
    "van-mounted-platform": P("M6 52V36h28v16z") + P("M34 52V40h10l8 6v6z") + wheel(16, 53, 4) + wheel(42, 53, 4) + P("M20 36L14 16l24-6", o=1) + basket(36, 2),
    "push-around-lift": R(14, 48, 36, 6, 2) + wheel(20, 56, 3) + wheel(44, 56, 3) + R(28, 18, 8, 30, 1) + R(20, 8, 24, 14, 1, 1) + L(20, 14, 44, 14),
    # garden and landscaping
    "rotavator": L(8, 10, 24, 34) + L(4, 10, 14, 10) + R(22, 26, 22, 14, 2, 1) + C(40, 48, 8) + P("M40 40v16M32 48h16M34 42l12 12M46 42L34 54", o=1) + wheel(18, 50, 4),
    "wood-chipper": R(14, 28, 30, 18, 2, 1) + P("M14 28L6 16h14l6 12") + P("M38 28V12h14v6h-8v10", o=1) + wheel(24, 50, 6) + L(44, 44, 58, 44),
    "stump-grinder": L(10, 10, 24, 32) + L(6, 10, 16, 10) + R(20, 26, 20, 14, 2, 1) + C(46, 46, 9) + P("M46 37v-3M55 46h3M52 40l2-2M52 52l2 2M46 55v3", o=1) + wheel(22, 50, 5),
    "turf-cutter": L(8, 10, 22, 32) + L(4, 10, 14, 10) + R(20, 24, 22, 14, 2, 1) + wheel(26, 48, 6) + P("M38 38l12 14H34", o=1) + P("M6 56h30c8 0 8-8 16-8", o=1),
    "lawn-scarifier": L(10, 8, 22, 34) + L(6, 8, 16, 8) + P("M14 34h36v12H14z", 1) + wheel(20, 50, 5) + wheel(44, 50, 5) + P("M28 46v8M32 46v8M36 46v8", o=1),
    "hedge-trimmer": R(6, 24, 20, 14, 3, 1) + P("M10 24c0-8 12-8 12 0", o=1) + P("M26 28h32v6H26z") + P("M30 28l2-5 2 5M38 28l2-5 2 5M46 28l2-5 2 5M30 34l2 5 2-5M38 34l2 5 2-5M46 34l2 5 2-5", o=1),
    "log-splitter": R(8, 40, 48, 6, 2) + L(14, 46, 12, 56) + L(50, 46, 52, 56) + R(8, 26, 14, 14, 2, 1) + L(22, 33, 30, 33) + C(40, 31, 8) + C(40, 31, 3) + P("M56 24v16l-6-8z"),
    # flooring
    "floor-sander": sander(False),
    "edging-sander": R(20, 14, 24, 20, 4, 1) + P("M24 14c0-8 16-8 16 0", o=1) + P("M12 46h40l-4-12H16z") + L(44, 22, 54, 18) + L(10, 52, 54, 52),
    "floor-stripper": L(50, 6, 36, 34) + L(44, 6, 56, 6) + R(18, 30, 24, 12, 2, 1) + wheel(38, 48, 5) + P("M18 42L6 54h14", o=1) + L(4, 56, 58, 56),
    "floor-polisher": sander(True) + L(10, 56, 52, 56),
    "carpet-stretcher": R(6, 26, 14, 12, 2, 1) + P("M6 38v4M10 38v4M14 38v4M18 38v4", o=1) + R(20, 29, 30, 6, 1) + R(50, 24, 8, 16, 2) + L(34, 29, 40, 16) + L(36, 16, 46, 16),
    # cleaning
    "carpet-cleaner": P("M22 20h20v26H22z", 1) + L(32, 20, 32, 8) + L(26, 8, 38, 8) + P("M14 54h36v-4a4 4 0 00-4-4H18a4 4 0 00-4 4z") + L(26, 28, 38, 28),
    "pressure-washer": R(12, 22, 24, 26, 3, 1) + L(18, 22, 18, 10, 30, 10, 30, 22) + wheel(18, 52, 5) + P("M36 34c10 0 6-14 14-14", o=1) + L(46, 20, 58, 14) + P("M58 8v3M60 16h-3M54 9l2 2", o=1),
    "industrial-vacuum": R(16, 22, 26, 26, 3) + R(14, 14, 30, 8, 2, 1) + wheel(20, 52, 4) + wheel(38, 52, 4) + P("M42 30c12 0 12 8 12 14v10", o=1) + L(48, 56, 60, 56),
    "steam-cleaner": R(10, 30, 28, 18, 4, 1) + wheel(16, 52, 4) + wheel(32, 52, 4) + P("M38 38c10 0 8-12 16-12", o=1) + P("M48 16c-3-3 3-5 0-8M55 18c-3-3 3-5 0-8", o=1) + L(16, 30, 16, 24, 32, 24, 32, 30),
    "drain-jetter": R(8, 30, 30, 18, 2, 1) + C(23, 39, 6) + C(23, 39, 2) + wheel(14, 52, 4) + wheel(32, 52, 4) + P("M38 40c14 0 6 14 18 14", o=1) + P("M56 54l4-3M56 54l4 3M56 54h5", o=1),
    # heating, cooling and drying
    "dehumidifier": R(16, 10, 32, 40, 3) + R(22, 16, 20, 10, 1, 1) + L(22, 32, 42, 32) + L(22, 38, 42, 38) + wheel(22, 54, 3) + wheel(42, 54, 3) + P("M32 42c-3 4-3 6 0 6s3-2 0-6z", o=1),
    "space-heater": P("M16 24h28a6 6 0 016 6v8a6 6 0 01-6 6H16z", 1) + C(14, 34, 10) + C(14, 34, 3) + L(20, 44, 16, 56) + L(40, 44, 44, 56) + P("M54 28c3 2 3 4 0 6M58 24c5 4 5 12 0 16", o=1) + L(24, 24, 24, 16, 36, 16, 36, 24),
    "fan-heater": R(14, 18, 36, 30, 4, 1) + C(32, 33, 10) + P("M32 33l6-6M32 33l-8-2M32 33l2 8", o=1) + L(20, 48, 18, 56) + L(44, 48, 46, 56) + L(26, 18, 26, 12, 38, 12, 38, 18),
    "air-mover": P("M12 50V26a16 16 0 0132 0v6h10v18z", 1) + C(28, 28, 9) + C(28, 28, 2) + L(48, 38, 48, 44) + L(52, 38, 52, 44) + L(8, 54, 58, 54),
    "air-conditioner": R(16, 12, 32, 38, 3) + R(20, 16, 24, 8, 1, 1) + L(22, 30, 42, 30) + L(22, 35, 42, 35) + L(22, 40, 42, 40) + wheel(22, 54, 3) + wheel(42, 54, 3) + P("M52 20h6M52 26h8M52 32h6", o=1),
    # generators and power
    "portable-generator": P("M10 16h44v36H10z", o=1) + R(16, 22, 32, 24, 2, 1) + R(24, 26, 16, 16, 2) + bolt(31, 27) + L(10, 52, 6, 56) + L(54, 52, 58, 56),
    "diesel-generator": R(6, 18, 52, 30, 3, 1) + R(12, 24, 16, 12, 1) + bolt(41, 25) + L(12, 42, 28, 42) + L(10, 48, 10, 54, 54, 54, 54, 48),
    "transformer": R(16, 22, 32, 30, 3, 1) + P("M22 22v-6a10 10 0 0120 0v6", o=1) + C(26, 36, 4) + C(38, 36, 4) + L(22, 46, 42, 46),
    "extension-lead": C(28, 32, 18) + C(28, 32, 7, 1) + L(28, 14, 28, 25) + L(28, 39, 28, 50) + P("M44 40c10 4 4 14 12 14", o=1) + R(52, 52, 8, 6, 1),
    "power-bank": R(10, 18, 44, 34, 3) + R(16, 24, 20, 22, 2, 1) + bolt(25, 27) + L(42, 26, 48, 26) + L(42, 32, 48, 32) + L(42, 38, 48, 38) + L(22, 18, 22, 12, 42, 12, 42, 18),
    # lighting
    "led-site-light": tripod(R(18, 8, 28, 18, 2, 1) + L(24, 14, 40, 14) + L(24, 20, 40, 20), 26),
    "lighting-tower": R(10, 40, 34, 10, 2) + wheel(20, 52, 4) + L(44, 46, 58, 46) + L(28, 40, 28, 14) + R(14, 6, 12, 8, 1, 1) + R(30, 6, 12, 8, 1, 1) + L(20, 14, 36, 14),
    "festoon-lighting": P("M4 14c14 12 42 12 56 0", o=1) + "".join(L(x, y, x, y + 4) + C(x, y + 9, 4, 1) for x, y in ((14, 20), (26, 23), (38, 23), (50, 20))),
    "balloon-light": tripod(C(32, 18, 14, 1) + P("M24 18a8 8 0 018-8", o=1), 32),
    # pumps
    "submersible-pump": R(22, 20, 20, 30, 4, 1) + L(22, 42, 42, 42) + P("M26 50v4M32 50v4M38 50v4", o=1) + P("M32 20V8", o=1) + P("M42 28c12 0 14-10 14-20", o=1) + P("M26 20c0-6 12-6 12 0", o=1),
    "puddle-pump": P("M12 50h40l-6-22H18z", 1) + P("M24 28c0-8 16-8 16 0", o=1) + P("M44 36c10 0 12-12 12-24", o=1) + L(6, 54, 58, 54) + L(20, 44, 44, 44),
    "centrifugal-pump": pump(P("M8 22h40v30H8z", o=1) + C(26, 38, 10, 1) + C(26, 38, 3) + R(34, 24, 12, 8, 1)),
    "diaphragm-pump": pump(R(12, 30, 34, 20, 3, 1) + P("M18 30a11 11 0 0122 0", o=1) + L(29, 19, 29, 12) + L(24, 12, 34, 12) + wheel(20, 54, 3) + wheel(38, 54, 3)),
    # lifting and handling
    "pallet-truck": L(14, 8, 14, 42) + P("M8 8h12", o=1) + R(8, 30, 14, 16, 2, 1) + R(22, 44, 36, 4, 1) + wheel(16, 52, 4) + wheel(52, 52, 3),
    "plasterboard-lifter": L(32, 56, 32, 22) + L(32, 46, 18, 58) + L(32, 46, 46, 58) + R(6, 10, 52, 6, 1, 1) + L(32, 22, 16, 16) + L(32, 22, 48, 16) + C(38, 36, 4) + L(42, 36, 48, 36),
    "chain-hoist": P("M26 6h12", o=1) + P("M32 6v6", o=1) + R(20, 12, 24, 16, 4, 1) + C(32, 20, 4) + P("M28 28v6m0 3v6m0 3v4a4 4 0 008 0", o=1) + P("M40 28c0 12 2 16-2 24", o=1),
    "engine-crane": L(12, 56, 52, 56) + L(18, 56, 18, 20) + L(18, 20, 50, 10) + L(18, 40, 34, 15) + R(14, 30, 8, 14, 1, 1) + P("M48 11v14a3 3 0 006 0", o=1) + wheel(14, 57, 2) + wheel(50, 57, 2),
    "material-lift": L(8, 56, 56, 56) + wheel(12, 57, 2) + wheel(52, 57, 2) + R(18, 8, 8, 48, 1) + C(13, 40, 4) + L(13, 40, 8, 34) + P("M26 34h30v5H26z", 1) + R(34, 18, 18, 16, 1) + L(43, 18, 43, 34),
    "stair-climber": P("M4 56h14V44h14V32h14V20h14", o=1) + L(30, 6, 38, 34) + R(34, 12, 14, 16, 1, 1) + C(40, 36, 4) + C(46, 28, 3) + L(26, 6, 34, 6),
    # plumbing and drains
    "drain-rods": L(8, 50, 42, 16) + L(14, 56, 48, 22) + C(25, 33, 1.6) + C(31, 39, 1.6) + L(19, 39, 25, 45) + L(33, 25, 39, 31) + P("M40 10l6 6-6 6-6-6z", 1) + P("M48 22c6 0 4 8 10 8", o=1),
    "pipe-freezer": R(8, 26, 48, 10, 3) + R(22, 20, 20, 22, 3, 1) + P("M32 24v14M26 27l12 8M38 27l-12 8", o=1) + P("M32 42c0 10-12 6-12 14", o=1),
    "pipe-bender": P("M14 10h36", o=1) + P("M32 10v10", o=1) + P("M14 44a18 18 0 0136 0z", 1) + P("M8 30c8 0 10 8 24 8s16-8 24-8", o=1) + L(14, 44, 14, 56) + L(50, 44, 50, 56),
    "drain-camera": R(8, 14, 24, 18, 2) + R(12, 18, 16, 10, 1, 1) + C(40, 44, 12) + C(40, 44, 5) + P("M28 44c-12 0-14 10-22 10", o=1) + L(20, 32, 20, 38),
    "pipe-threader": R(8, 24, 26, 18, 3, 1) + P("M12 24c0-8 14-8 14 0", o=1) + C(44, 33, 11) + C(44, 33, 5) + L(49, 33, 60, 33) + P("M44 22v-4M44 44v4", o=1),
    "power-flush": R(18, 22, 24, 30, 3) + R(22, 10, 16, 12, 2, 1) + L(18, 38, 42, 38) + P("M42 30c10 0 10-10 16-10", o=1) + P("M18 30C8 30 8 20 4 20", o=1) + wheel(24, 56, 3) + wheel(36, 56, 3),
    # decorating
    "wallpaper-stripper": R(8, 30, 26, 22, 3, 1) + L(14, 30, 14, 24, 28, 24, 28, 30) + P("M34 40c10 0 6-20 14-20", o=1) + R(42, 8, 14, 12, 1) + P("M46 26c-2 3 2 4 0 7M52 26c-2 3 2 4 0 7", o=1),
    "paint-sprayer": R(8, 26, 22, 26, 3, 1) + L(12, 26, 12, 18, 26, 18, 26, 26) + P("M30 38c10 0 6-18 14-18", o=1) + P("M44 14h8v10h-4v6h-4z") + P("M56 14l4-2M56 19h5M56 24l4 2", o=1),
    "artex-remover": P("M6 12h14l6 6-6 6H6z", o=1) + R(26, 26, 12, 28, 2) + P("M22 14h22l6 12H16z", 1) + P("M12 34l-4 4M10 44l-4 2", o=1) + L(26, 46, 38, 46),
    "dust-sheets-and-trestles": P("M6 22c8-4 12 4 20 0s12 4 20 0 8 2 12 0v8H6z", 1) + L(6, 30, 58, 30) + L(16, 30, 10, 56) + L(16, 30, 24, 56) + L(48, 30, 40, 56) + L(48, 30, 54, 56) + L(13, 46, 21, 46) + L(43, 46, 52, 46),
    "heat-gun": P("M8 16h30v14H8z", 1) + P("M16 30v20h12V30", o=0) + R(38, 19, 10, 8, 1) + P("M52 18c3 2 3 8 0 10M57 15c5 4 5 12 0 16", o=1) + L(16, 40, 28, 40),
    # welding
    "mig-welder": welder(P("M44 38c10 0 6-18 14-22", o=1) + P("M56 12l4-2-1 5z", 1)),
    "arc-welder": welder(P("M44 40c8 0 10-8 10-16", o=1) + L(54, 24, 54, 12) + P("M50 8l2 3M58 8l-2 3M54 5v3", o=1)),
    "welder-generator": P("M6 14h52v40H6z", o=1) + R(12, 20, 40, 28, 2, 1) + R(18, 26, 14, 14, 2) + bolt(24, 26) + C(42, 30, 3) + C(42, 40, 3),
    "plasma-cutter": R(8, 26, 30, 26, 3) + L(14, 26, 14, 20, 32, 20, 32, 26) + R(14, 32, 18, 8, 1, 1) + P("M38 42c10 0 8-22 16-26", o=1) + P("M54 16l-2 10", o=1) + P("M50 30l2 4 2-4M48 36h8", o=1),
    # fencing and site safety
    "temporary-fencing": R(10, 10, 44, 38, 2) + P("M18 10v38M26 10v38M34 10v38M42 10v38M10 22h44M10 34h44", o=1) + R(4, 50, 16, 6, 1, 1) + R(44, 50, 16, 6, 1, 1),
    "pedestrian-barrier": R(8, 16, 48, 22, 2) + R(8, 16, 48, 8, 2, 1) + P("M18 24v14M28 24v14M38 24v14M48 24v14", o=1) + L(12, 38, 12, 52) + L(52, 38, 52, 52) + L(6, 54, 18, 54) + L(46, 54, 58, 54),
    "road-plate": P("M4 40l16-14h40L44 40z", 1) + P("M4 40v6h40v-6M44 46l16-14v-6", o=1) + C(22, 33, 1.5) + C(42, 33, 1.5),
    "traffic-cones-and-signs": P("M14 54l8-34h6l8 34z", 1) + L(8, 54, 42, 54) + L(18, 38, 32, 38) + P("M46 8l12 20H34z") + L(46, 28, 46, 54) + L(46, 15, 46, 21),
    "cable-detector": L(36, 8, 26, 36) + R(30, 6, 14, 10, 2, 1) + R(18, 36, 14, 18, 2) + P("M40 50c3-3 3-9 0-12M46 54c6-6 6-14 0-20", o=1) + L(6, 58, 58, 58),
    # trailers
    "plant-trailer": trailer(P("M8 44v-8h34v8") + P("M8 36L2 26", o=1) + R(18, 26, 14, 10, 1, 1)),
    "tipping-trailer": trailer(P("M6 34l36-14 4 12-34 12z", 1) + L(30, 44, 34, 30)),
    "box-trailer": trailer(R(8, 14, 38, 30, 2, 1) + L(27, 14, 27, 44)),
    "flatbed-trailer": trailer(R(8, 36, 40, 8, 1, 1) + L(8, 36, 8, 26) + L(48, 36, 48, 26)),
    "car-transporter": trailer(P("M10 38c0-4 4-4 6-4l5-8h14l6 8c4 0 5 0 5 4z", 1) + L(8, 38, 48, 38) + L(4, 38, 4, 44, 8, 44)),
}


def main(argv: list[str]) -> int:
    out = Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for slug, inner in ART.items():
        (out / f"{slug}.svg").write_text(svg(inner))
    print(f"{len(ART)} drawings written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
