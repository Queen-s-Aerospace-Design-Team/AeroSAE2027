#!/usr/bin/env python3
"""
Write the drone's meshes (meshes/*.obj), which are only for looks.

Metres from base_link: x forward, y left, z up. Shapes are scaled from the configuration drawing
by its 1.336 m wingspan. Run again after changing a number; positions shared with
model.sdf.xacro must be changed there too.
"""

import math
from pathlib import Path

OUT = Path(__file__).parent / 'meshes'
HALF_SPAN = 0.668
WING = {'le': 0.043, 'z': 0.030, 'root': 0.172, 'tip': 0.154, 'camber': 0.04, 'thick': 0.15}
AILERON = {'start': 0.12, 'end': 0.583, 'hinge': 0.78}   # span in metres, hinge as chord fraction
TAIL = {'span': 0.336, 'root_le': -0.419, 'root': 0.108, 'tip_le': -0.442, 'tip': 0.083,
        'z': 0.017, 'thick': 0.09}
RUDDERVATOR = {'start': 0.05, 'end': 0.30, 'hinge': 0.60}


class Mesh:
    """Triangles with one averaged normal per vertex."""

    def __init__(self):
        self.points, self.faces = [], []

    def loft(self, rings):
        """Skin a list of equal-length closed rings and cap both ends."""
        size, base = len(rings[0]), len(self.points)
        for ring in rings:
            self.points += ring
        for i in range(len(rings) - 1):
            for j in range(size):
                a, b = base + i * size + j, base + i * size + (j + 1) % size
                self.faces += [(a, b, b + size), (a, b + size, a + size)]
        for ring, flip in ((rings[0], True), (rings[-1], False)):
            start = len(self.points)
            self.points += ring + [tuple(sum(p[k] for p in ring) / size for k in range(3))]
            for j in range(size):
                face = (start + j, start + (j + 1) % size, start + size)
                self.faces.append(face[::-1] if flip else face)
        return self

    def save(self, name):
        """Write an OBJ with every face pointing out."""
        def cross(face):
            a, b, c = (self.points[i] for i in face)
            u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
            return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])

        volume = sum(sum(self.points[f[0]][k] * cross(f)[k] for k in range(3)) for f in self.faces)
        faces = self.faces if volume > 0 else [f[::-1] for f in self.faces]
        normals = [[0.0, 0.0, 0.0] for _ in self.points]
        for face in faces:
            n = cross(face)
            for i in face:
                for k in range(3):
                    normals[i][k] += n[k]
        lines = ['# Written by generate_meshes.py', f'o {name}']
        lines += ['v %.5f %.5f %.5f' % p for p in self.points]
        for n in normals:
            length = math.hypot(*n) or 1.0
            lines.append('vn %.3f %.3f %.3f' % tuple(k / length for k in n))
        lines += ['f ' + ' '.join(f'{i + 1}//{i + 1}' for i in f) for f in faces]
        (OUT / f'{name}.obj').write_text('\n'.join(lines) + '\n')


def section(camber, thick, start=0.0, end=1.0, n=14):
    """Return (chord fraction, height) around a 4-digit NACA section cut to [start, end]."""
    def at(c, side):
        t = 5 * thick * (0.2969 * math.sqrt(c) - 0.1260 * c - 0.3516 * c ** 2 + 0.2843 * c ** 3
                         - 0.1036 * c ** 4)
        p = 0.4
        mean = camber * ((2 * p * c - c * c) / p ** 2 if c < p
                         else (1 - 2 * p + 2 * p * c - c * c) / (1 - p) ** 2)
        return c, mean + side * max(t, 0.002)
    steps = [start + (end - start) * (1 - math.cos(math.pi * i / n)) / 2 for i in range(n + 1)]
    return [at(c, 1) for c in steps[::-1]] + [at(c, -1) for c in steps]


def wing_part(y0, y1, start=0.0, end=1.0):
    def ring(y):
        chord = WING['root'] + (WING['tip'] - WING['root']) * abs(y) / HALF_SPAN
        return [(WING['le'] - c * chord, y, WING['z'] + h * chord)
                for c, h in section(WING['camber'], WING['thick'], start, end)]
    return [ring(y0), ring(y1)]


def tail_part(side, s0, s1, start=0.0, end=1.0):
    """Panel at 45 degrees; s is the distance along it. side: 1 left, -1 right."""
    q = math.sqrt(0.5)

    def ring(s):
        f = s / TAIL['span']
        le = TAIL['root_le'] + (TAIL['tip_le'] - TAIL['root_le']) * f
        chord = TAIL['root'] + (TAIL['tip'] - TAIL['root']) * f
        return [(le - c * chord, side * q * (s - h * chord), TAIL['z'] + q * (s + h * chord))
                for c, h in section(0.0, TAIL['thick'], start, end)]
    return [ring(s0), ring(s1)]


def with_cutout(part, span, cut):
    """Full-chord surface with the moving part's area left out."""
    gap = 0.002
    return (Mesh().loft(part(0.0, cut['start'] - gap))
            .loft(part(cut['start'] - gap, cut['end'] + gap, 0.0, cut['hinge'] - 0.01))
            .loft(part(cut['end'] + gap, span)))


def fuselage():
    rings = []
    nose, full, taper, end = 0.278, 0.13, -0.12, -0.272
    for i in range(41):
        if i <= 20:   # rounded nose, points packed towards the tip
            a = math.pi / 2 * i / 20
            x, grow = nose - (nose - full) * (1 - math.cos(a)), math.sin(a) ** 0.9 if i else 0.01
            width, top, bottom = 0.048 * grow, 0.002 + 0.047 * grow, 0.002 - 0.049 * grow
        else:         # straight body, then a taper up to the tail boom
            x = full + (end - full) * (i - 20) / 20
            f = max(0.0, (taper - x) / (taper - end))
            s = f * f * (3 - 2 * f)
            width, top, bottom = 0.048 - 0.037 * s, 0.049 - 0.021 * s, -0.047 + 0.053 * s
        mid, half = (top + bottom) / 2, (top - bottom) / 2
        rings.append([(x, width * math.cos(2 * math.pi * j / 32),
                       mid + half * math.sin(2 * math.pi * j / 32)) for j in range(32)])
    return Mesh().loft(rings)


def propeller(direction):
    """Three blades. direction: 1 turns counterclockwise seen from above, -1 clockwise."""
    mesh = Mesh().loft([[(0.009 * math.cos(math.pi * j / 8), 0.009 * math.sin(math.pi * j / 8), z)
                         for j in range(16)] for z in (-0.004, 0.005)])
    for blade in range(3):
        turn = 2 * math.pi * blade / 3
        rings = []
        for r, chord, pitch in ((0.006, 0.010, 35), (0.030, 0.019, 27), (0.060, 0.016, 17),
                                (0.083, 0.008, 12)):
            ring = []
            for j in range(10):
                a = 2 * math.pi * j / 10
                c, h = chord / 2 * math.cos(a), 0.0012 * math.sin(a)
                p = math.radians(pitch)
                y, z = c * math.cos(p) - h * math.sin(p), c * math.sin(p) + h * math.cos(p)
                y *= direction
                ring.append((r * math.cos(turn) - y * math.sin(turn),
                             r * math.sin(turn) + y * math.cos(turn), z))
            rings.append(ring)
        mesh.loft(rings)
    return mesh


def main():
    OUT.mkdir(exist_ok=True)
    fuselage().save('fuselage')
    propeller(1).save('propeller_ccw')
    propeller(-1).save('propeller_cw')
    for name, side in (('left', 1), ('right', -1)):
        def wing(y0, y1, *cut, side=side):
            return wing_part(side * y0, side * y1, *cut)

        def tail(s0, s1, *cut, side=side):
            return tail_part(side, s0, s1, *cut)

        with_cutout(wing, HALF_SPAN, AILERON).save(f'{name}_wing')
        with_cutout(tail, TAIL['span'], RUDDERVATOR).save(f'{name}_tail')
        Mesh().loft(wing(AILERON['start'], AILERON['end'], AILERON['hinge'], 1.0)
                    ).save(f'{name}_aileron')
        Mesh().loft(tail(RUDDERVATOR['start'], RUDDERVATOR['end'], RUDDERVATOR['hinge'], 1.0)
                    ).save(f'{name}_ruddervator')


if __name__ == '__main__':
    main()
