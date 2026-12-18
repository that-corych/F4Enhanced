#!/usr/bin/env python3
"""CPU analytical fixture for F4InlineRT. This does not execute DXR."""
import math

WIDTH, HEIGHT = 320, 180
FLOOR = -0.65
BOX_MIN = (-0.28, 1.10, 3.80)
BOX_MAX = (0.28, 1.60, 4.20)
ORIGIN = (0., 0., 0.)
SUN = (-0.466252404, 0.839254327, -0.279751443)
TILT = math.radians(15.)
TAN_HALF_FOV = math.tan(math.radians(27.5))
FORWARD = (0., -math.sin(TILT), math.cos(TILT))
UP = (0., math.cos(TILT), math.sin(TILT))


def add(a, b):
    return tuple(x+y for x, y in zip(a,b))


def mul(x, gain):
    return tuple(v*gain for v in x)


def norm(x):
    return mul(x, 1/math.sqrt(sum(y*y for y in x)))


def box_hit(o, v):
    near, far = 0.00025, 120.0
    for start, direction, low, high in zip(o, v, BOX_MIN, BOX_MAX):
        if abs(direction) < 1e-12:
            if not low <= start <= high:
                return None
            continue
        a, b = sorted(((low-start)/direction, (high-start)/direction))
        near, far = max(near, a), min(far, b)
        if far < near:
            return None
    return near


def floor_hit(dir):
    if dir[1] >= 0:
        return None
    t = FLOOR/dir[1]
    p = mul(dir,t)
    if -5. <= p[0] <= 5. and 0.2 <= p[2] <= 10.:
        return (t,p)
    return None


def view_ray(x, y):
    h = (2 * (x+.5) / WIDTH - 1) * WIDTH / HEIGHT * TAN_HALF_FOV
    v = (1 - 2 * (y+.5) / HEIGHT) * TAN_HALF_FOV
    return norm(add(add(FORWARD, (h,0.,0.)), mul(UP,v)))


direct = bounce = shadow = 0
x0,y0,x1,y1=WIDTH,HEIGHT,0,0
for y in range(HEIGHT):
    for x in range(WIDTH):
        ray = view_ray(x,y)
        f = floor_hit(ray)
        db = box_hit(ORIGIN,ray)
        if db is not None and (f is None or db < f[0]):
            direct += 1
            continue
        if not f:
            continue
        t,p = f
        q = add(p, (0.,min(.004, max(.00050, t*.00025)),0.))
        reflected = (ray[0],-ray[1],ray[2])
        if box_hit(q,reflected) is not None:
            bounce += 1
            x0,y0,x1,y1=min(x0,x),min(y0,y),max(x1,x),max(y1,y)
        if box_hit(q,SUN) is not None:
            shadow += 1

assert direct == 0, direct
assert bounce > 0, bounce
assert shadow > 0, shadow
print(f'CPU fixture: direct witness {direct}; reflected witness {bounce}; shadow {shadow}; witness bounds {(x0,y0,x1,y1)} at {WIDTH}x{HEIGHT}.')
