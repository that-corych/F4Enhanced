#!/usr/bin/env python3
"""Independent CPU geometry checks; not a ReShade/game rendering test."""
import math
FAR=1000
LENS=(math.tan(math.radians(58*0.5))*16/9, math.tan(math.radians(58*0.5)))
NEAR=1/(FAR-1)
def unproject(uv,d):
    z=d+NEAR
    return ((2*uv[0]-1)*LENS[0]*z,(2*uv[1]-1)*LENS[1]*z,z)
def project(p):
    return (p[0]/(p[2]*LENS[0])*.5+.5,p[1]/(p[2]*LENS[1])*.5+.5)
def valid(d):
    return .000002 < d < .999
def add(p,q):
    return tuple(a+b for a,b in zip(p,q))
def mul(p,s):
    return tuple(a*s for a in p)
def dot(p,q):
    return sum(a*b for a,b in zip(p,q))
def reflect(i,n):
    return add(i,mul(n,-2*dot(i,n)))
def norm(p):
    return mul(p,1/math.sqrt(dot(p,p)))
def scene(uv):
    v=unproject(uv,1-NEAR)
    zfloor=.068/v[1] if v[1]>0 else math.inf
    return min(zfloor,.4)-NEAR
def march(uv,scene,n,steps=32):
    d=scene(uv)
    if not valid(d) or d>=.25:
        return None
    p=unproject(uv,d)
    ray=reflect(norm(p),n)
    origin=add(add(p,mul(n,max(.000012,p[2]*.004))),mul(ray,max(.00001,p[2]*.008)))
    front=False
    prev=0
    reach=p[2]*.75
    pix=(1/1920,1/1080)
    inside=lambda v: all(a<b<c for a,b,c in zip(pix,v,(1-pix[0],1-pix[1])))
    for i in range(1,steps+1):
        s=i/steps
        t=reach*s*(.32+.68*s)
        q=add(origin,mul(ray,t))
        if q[2]<=NEAR: break
        h=project(q)
        if not inside(h): break
        pixel_sep=max(abs(a-b)/c for a,b,c in zip(h,uv,pix))
        sd=scene(h)
        if not valid(sd) or pixel_sep<=3:
            front=False
            prev=t
            continue
        delta=q[2]-(sd+NEAR)
        if front and delta>=0:
            lo,hi=prev,t
            good=True
            for _ in range(4):
                m=(lo+hi)*.5
                q=add(origin,mul(ray,m))
                dd=scene(project(q))
                good &= valid(dd)
                if q[2]>=dd+NEAR: hi=m
                else: lo=m
            hit=add(origin,mul(ray,hi))
            hituv=project(hit)
            hz=scene(hituv)
            if good and valid(hz) and abs(hit[2]-(hz+NEAR))<max(.000009,hit[2]*.016):
                return hit
        front=delta<0
        prev=t

assert abs(NEAR-1/999)<1e-10
for uv in [(0.01,.12),(.5,.5),(.93,.79)]:
    for d in [.00022,.02,.22,.8]:
        assert math.dist(uv,project(unproject(uv,d)))<1e-12
uv=project((0,.068,.24))
assert math.isclose(scene(uv)+NEAR,.24,rel_tol=1e-8)
h=march(uv,scene,(0,-1,0))
assert h and .3995<=h[2]<=.401, h
# Nothing usable at the current pixel (sky/missing depth).
assert march(uv,lambda _:1,(0,-1,0)) is None
assert march(uv,lambda _:0,(0,-1,0)) is None
# Floor continuing off-screen cannot provide an intersection above the floor.
def only_floor(tc):
    v=unproject(tc,1-NEAR)
    return min(.068/v[1],1) - NEAR if v[1]>0 else 1
assert march(uv,only_floor,(0,-1,0)) is None
print("PASS: view/project round-trip, synthetic floor-to-wall hit, sky and unavailable depth, no reflection from off-screen geometry")
