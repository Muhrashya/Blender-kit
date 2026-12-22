"""
Bodies: a skeleton that fits itself into a figure (two or four legs), and movement for it - walk, run, sneak, idle,
jump, sit, wave, or poses given in plain words ("hand_R at the cup"). Feet stay where they stand: legs and arms are
solved from the foot and hand positions, so nothing slides. Works on rigs from other programs when their bones have
the usual names.
"""
import math
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    from mathutils import Matrix, Quaternion, Vector
except ImportError:
    bpy = None
    Matrix = Quaternion = Vector = None

try:
    from .rigging_anim import _attach_to_armature, _BODY_TOOLS, _iter_action_fcurves
except ImportError:
    from rigging_anim import _attach_to_armature, _BODY_TOOLS, _iter_action_fcurves


# ------------------------------------------------------------------------------------------------ which bone is what
def _bm_role(name: str) -> Optional[str]:
    """'thigh.L' for thigh.L, thigh_l, LeftUpLeg, DEF-thigh.L, J_Bip_L_UpperLeg ... None for fingers, twists, helpers."""
    raw = name.split(":")[-1]
    low = raw.lower()
    for pre in ("def-", "org-", "mch-", "j_bip_", "bip01 ", "bip001 "):
        if low.startswith(pre):
            low = low[len(pre):]
    if re.search(r"thumb|index|middle|ring|pinky|little|finger|twist|pole|ctrl|control|target|nub|breast|eyelid|eyebrow", low) \
            or re.search(r"(^|[._\- ])(ik|roll|end)($|[._\- ])", low):
        return None
    side = None
    if re.search(r"(^|[._\- ])l($|[._\- ])", low) or low.startswith("left") or low.endswith("left"):
        side = "L"
    elif re.search(r"(^|[._\- ])r($|[._\- ])", low) or low.startswith("right") or low.endswith("right"):
        side = "R"
    core = re.sub(r"left|right", "", low)
    core = re.sub(r"(^|[._\- ])[lr](?=$|[._\- ])", "", core)
    core = re.sub(r"[^a-z0-9]", "", core)
    if core.startswith(("ear", "eye", "jaw", "hair")):
        return None
    if side:
        front = "front" in core or "fore" in core and "leg" in core
        for key, words in (("toe", ("toe", "ball")), ("foot", ("foot", "ankle", "paw")), ("meta", ("metatars", "metacarp", "hock")),
                           ("thigh", ("thigh", "upleg", "upperleg")), ("calf", ("calf", "shin", "lowerleg")),
                           ("forearm", ("forearm", "lowerarm")), ("hand", ("hand", "wrist")),
                           ("clavicle", ("clavicle", "shoulder", "collar", "scapula")), ("upperarm", ("upperarm", "humerus"))):
            if any(w in core for w in words):
                return f"{key}{'.F' if front and key in ('foot', 'toe', 'thigh', 'calf') else ''}.{side}"
        if core == "arm":
            return f"upperarm.{side}"
        if core == "leg":
            return f"calf.{side}"
        return None
    if core in ("root", "master", "armature"):
        return "root"
    if core in ("pelvis", "hips", "hip"):
        return "pelvis"
    if core.startswith("neck"):
        return "neck"
    if core.startswith("head"):
        return "head"
    if core.startswith(("spine", "chest", "torso", "upperchest", "abdomen")):
        return "spine"
    if core.startswith("tail"):
        return "tail"
    return None


class _Body:
    """Forward kinematics in plain matrices, plus 'put this bone at that angle' and two-bone solving."""

    def __init__(self, arm):
        self.arm = arm
        bones = arm.data.bones
        self.order = [b.name for b in bones]  # parents come first in Blender's list only by hierarchy walk
        self.order = []

        def walk(b):
            self.order.append(b.name)
            for c in b.children:
                walk(c)
        for b in bones:
            if b.parent is None:
                walk(b)
        self.rest = {b.name: b.matrix_local.copy() for b in bones}
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in bones}
        self.head = {b.name: b.head_local.copy() for b in bones}
        self.tail = {b.name: b.tail_local.copy() for b in bones}
        self.connected = {b.name: b.use_connect for b in bones}
        self.roles: Dict[str, List[str]] = {}
        for n in self.order:
            r = _bm_role(n)
            if r:
                self.roles.setdefault(r, []).append(n)
        if "pelvis" not in self.roles and self.roles.get("spine") and self.roles.get("thigh.L"):
            top = self.parent[self.roles["thigh.L"][0]]
            if top in self.roles["spine"]:  # rigs whose first spine bone is the pelvis
                self.roles["spine"].remove(top)
                self.roles["pelvis"] = [top]
        self.up = Vector((0, 0, 1))
        fl, fr = self.one("foot.L"), self.one("foot.R")
        self.fwd = Vector((0, -1, 0))
        if fl and fr:
            d = Vector((0, 0, 0))
            for f in (fl, fr):
                t = self.one("toe.L" if f == fl else "toe.R")
                d += (self.tail[t] if t else self.tail[f]) - self.head[f]
            d.z = 0
            if d.length > 1e-4:
                d.normalize()
                self.fwd = Vector((0, round(d.y), 0)) if abs(d.y) > 0.9 else (Vector((round(d.x), 0, 0)) if abs(d.x) > 0.9 else d)
        self.left = self.up.cross(self.fwd)
        self.basis: Dict[str, Any] = {}
        self._m: Dict[str, Any] = {}

    def one(self, role: str) -> Optional[str]:
        return (self.roles.get(role) or [None])[0]

    # turns: positive pitch swings a hanging limb forward (and lifts toes), positive yaw brings the left side forward
    def pitch(self, deg: float):
        return Quaternion((-self.up).cross(self.fwd).normalized(), math.radians(deg))

    def yaw(self, deg: float):
        return Quaternion(self.left.cross(self.fwd).normalized(), math.radians(deg))

    def tilt(self, deg: float):  # positive leans to the left
        return Quaternion(self.up.cross(self.left).normalized(), math.radians(deg))

    def clear(self):
        self.basis, self._m = {}, {}

    def base(self, name: str):
        p = self.parent[name]
        return self.rest[name].copy() if p is None else self.world(p) @ self.rest[p].inverted() @ self.rest[name]

    def world(self, name: str):
        if name not in self._m:
            self._m[name] = self.base(name) @ self.basis.get(name, Matrix.Identity(4))
        return self._m[name]

    def at(self, name: str):
        return self.world(name).translation.copy()

    def turn(self, name: str):
        """How far this bone is turned from its rest pose, in armature space."""
        return self.world(name).to_quaternion() @ self.rest[name].to_quaternion().inverted()

    def set(self, name: Optional[str], delta, place=None):
        """Turn a bone to an absolute angle (rest pose = no turn) and, for free bones, put its head somewhere."""
        if name is None:
            return
        for k in [k for k in self._m if k == name or self._under(k, name)]:
            self._m.pop(k)
        b = self.base(name)
        q = b.to_quaternion().inverted() @ delta @ self.rest[name].to_quaternion()
        m = q.to_matrix().to_4x4()
        if place is not None:
            m.translation = b.inverted() @ Vector(place)
        self.basis[name] = m
        self._m.pop(name, None)

    def _under(self, name: str, top: str) -> bool:
        p = self.parent[name]
        while p is not None:
            if p == top:
                return True
            p = self.parent[p]
        return False

    def aim(self, upper: str, lower: str, end: str, up_dir, low_dir):
        """Point both bones of a limb somewhere by the shortest turn from their parent: no sudden roll in any pose."""
        p = self.parent[upper]
        turned = self.turn(p) if p else Quaternion()
        for bone, rest_dir, now in ((upper, self.head[lower] - self.head[upper], up_dir), (lower, self.head[end] - self.head[lower], low_dir)):
            turned = (turned @ rest_dir).rotation_difference(now) @ turned
            self.set(bone, turned)

    def limb(self, upper: str, lower: str, end: str, goal, pole):
        """Bend a two-bone limb so that the head of `end` reaches goal; the joint points towards pole."""
        a, b = (self.head[lower] - self.head[upper]).length, (self.head[end] - self.head[lower]).length
        start = self.base(upper).translation
        v = Vector(goal) - start
        d = max(abs(a - b) * 1.001 + 1e-5, min((a + b) * 0.9995, v.length))
        n = v.normalized() if v.length > 1e-6 else -self.up
        side = pole - n * pole.dot(n)
        if side.length < 1e-4:
            side = self.fwd - n * self.fwd.dot(n)
        side.normalize()
        x = (a * a - b * b + d * d) / (2 * d)
        knee = start + n * x + side * math.sqrt(max(0.0, a * a - x * x))
        hit = start + n * d
        self.aim(upper, lower, end, knee - start, hit - knee)
        return (hit - Vector(goal)).length

    def key(self, frame: float, last: Dict[str, Any]):
        for name in self.order:
            pb = self.arm.pose.bones.get(name)
            if name not in self.basis:
                continue
            m = self.basis[name]
            q = m.to_quaternion()
            if name in last and last[name].dot(q) < 0:
                q.negate()
            last[name] = q.copy()
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=frame, group=name)
            if not self.connected[name] and (m.translation.length > 1e-9 or name in last.get("_moved", set())):
                last.setdefault("_moved", set()).add(name)
                pb.location = m.translation
                pb.keyframe_insert("location", frame=frame, group=name)


# ------------------------------------------------------------------------------------------------------ gait tables
# frames per cycle at 24 fps | stride (one full cycle) and other lengths as a share of the body height
_BM_GAITS: Dict[str, Dict[str, float]] = {
    "normal": {"frames": 26, "stride": 0.71, "stance": 0.61, "lean": 3, "bob": 0.011, "sway": 0.014, "arm": 21, "elbow": 14, "lift": 0.045, "nod": 0, "crouch": 0.0, "yaw": 5},
    "slow": {"frames": 34, "stride": 0.6, "stance": 0.64, "lean": 2, "bob": 0.009, "sway": 0.016, "arm": 14, "elbow": 10, "lift": 0.035, "nod": 2, "crouch": 0.0, "yaw": 4},
    "tired": {"frames": 36, "stride": 0.5, "stance": 0.66, "lean": 11, "bob": 0.010, "sway": 0.024, "arm": 9, "elbow": 6, "lift": 0.02, "nod": 20, "crouch": 0.02, "yaw": 3},
    "proud": {"frames": 28, "stride": 0.78, "stance": 0.6, "lean": -3, "bob": 0.013, "sway": 0.012, "arm": 25, "elbow": 16, "lift": 0.05, "nod": -5, "crouch": 0.0, "yaw": 6},
    "sneaky": {"frames": 44, "stride": 0.52, "stance": 0.68, "lean": 24, "bob": 0.012, "sway": 0.02, "arm": 10, "elbow": 75, "lift": 0.09, "nod": -14, "crouch": 0.10, "yaw": 4},
    "heavy": {"frames": 38, "stride": 0.62, "stance": 0.66, "lean": 6, "bob": 0.017, "sway": 0.04, "arm": 14, "elbow": 22, "lift": 0.05, "nod": 3, "crouch": 0.03, "yaw": 7},
    "cartoon": {"frames": 20, "stride": 0.8, "stance": 0.56, "lean": 2, "bob": 0.03, "sway": 0.02, "arm": 42, "elbow": 30, "lift": 0.10, "nod": 0, "crouch": 0.01, "yaw": 9},
    "run": {"frames": 17, "stride": 1.35, "stance": 0.36, "lean": 11, "bob": 0.026, "sway": 0.008, "arm": 38, "elbow": 92, "lift": 0.17, "nod": -4, "crouch": 0.025, "yaw": 9},
    "sprint": {"frames": 13, "stride": 1.9, "stance": 0.27, "lean": 17, "bob": 0.028, "sway": 0.005, "arm": 52, "elbow": 95, "lift": 0.24, "nod": -10, "crouch": 0.03, "yaw": 11},
}
_BM_MOTIONS = ("walk", "run", "sneak", "idle", "jump", "sit", "wave", "poses")


def _bm_lerp(a, b, t):
    return a + (b - a) * t


def _bm_smooth(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def _bm_track(p: float, keys: List[Tuple[float, float]]) -> float:
    """Smooth value of a curve given as (phase, value) points."""
    for (a, va), (b, vb) in zip(keys[:-1], keys[1:]):
        if a <= p <= b:
            return _bm_lerp(va, vb, _bm_smooth((p - a) / max(1e-9, b - a)))
    return keys[-1][1]


class _Stand:
    """The figure on its feet: joints, foot points and body measures taken from the rest pose."""

    def __init__(self, body: _Body, ground: float):
        b = self.b = body
        self.ground = ground
        self.legs = []
        for side in "LR":
            up, lo, ft = b.one(f"thigh.{side}"), b.one(f"calf.{side}"), b.one(f"foot.{side}")
            meta = b.one(f"meta.{side}")
            if meta and b.parent.get(meta) == lo:  # animals: the hock is the ankle, the paw follows it
                ft = meta
            if up and lo and ft:
                self.legs.append(self._leg(side, up, lo, ft, b.one(f"toe.{side}") if not meta else None, 0.0 if side == "L" else 0.5, False))
        self.arms = {}
        for side in "LR":
            up, lo, ha = b.one(f"upperarm.{side}"), b.one(f"forearm.{side}"), b.one(f"hand.{side}")
            if up and lo and ha:
                self.arms[side] = {"upper": up, "lower": lo, "hand": ha, "collar": b.one(f"clavicle.{side}"), "out": b.left * (1 if side == "L" else -1),
                                   "len": (b.head[lo] - b.head[up]).length + (b.head[ha] - b.head[lo]).length}
        fronts = []
        for side in "LR":  # four legs: the front ones hang on the shoulder
            up, lo = b.one(f"upperarm.{side}") or b.one(f"thigh.F.{side}"), b.one(f"forearm.{side}") or b.one(f"calf.F.{side}")
            ft = next((n for n in b.roles.get(f"foot.{side}", []) + b.roles.get(f"foot.F.{side}", []) if lo and (b.parent.get(n) == lo)), None)
            if up and lo and ft and all(leg["end"] != ft for leg in self.legs):
                fronts.append(self._leg(side, up, lo, ft, None, 0.25 if side == "L" else 0.75, True))
        self.four = len(fronts) == 2
        if self.four:
            self.legs += fronts
            self.arms = {}
        tops = [b.tail[n].z for n in b.order]
        self.height = max(1e-3, max(tops) - ground)
        self.pelvis = b.one("pelvis") or (b.parent.get(self.legs[0]["upper"]) if self.legs else None)
        self.spine = b.roles.get("spine", [])
        self.neck, self.head = b.roles.get("neck", []), b.one("head")

    def _leg(self, side, up, lo, end, toe, phase, front):
        b = self.b
        ankle = b.head[end].copy()
        tip = b.tail[toe] if toe else max((b.tail[n] for n in [end] + [k for k in b.order if b._under(k, end)]), key=lambda v: v.dot(b.fwd))
        ball = (b.head[toe] if toe else ankle.lerp(tip, 0.65)).copy()
        ball.z = self.ground
        reach = max(1e-3, (tip - ankle).dot(b.fwd))
        heel = ankle - b.fwd * reach * 0.28
        heel.z = self.ground
        mid = b.head[lo] - b.head[up]
        whole = b.head[end] - b.head[up]
        off = mid - whole * (mid.dot(whole) / max(1e-9, whole.length_squared))
        bend = b.fwd if off.dot(b.fwd) >= -0.002 else -b.fwd  # knees point forward, elbows of animals backward
        return {"side": side, "upper": up, "lower": lo, "end": end, "toe": toe, "phase": phase, "front": front, "ankle": ankle,
                "ball": ball, "heel": heel, "pole": bend, "reach": mid.length + (b.head[end] - b.head[lo]).length}

    # ---- one picture of the body
    def pose(self, hips=(0.0, 0.0, 0.0), hips_turn=(0.0, 0.0, 0.0), chest=(0.0, 0.0, 0.0), head=(0.0, 0.0, 0.0),
             feet: Optional[Dict[int, Any]] = None, arms: Optional[Dict[str, Any]] = None):
        """hips = (left, forward, up) in metres; turns = (yaw, lean forward, tilt) in degrees; feet[i] = (left, forward,
        up, pitch, yaw); arms[side] = ("swing", forward, out, elbow) or ("reach", point)."""
        b = self.b
        b.clear()
        turn = lambda t: b.yaw(t[0]) @ b.pitch(-t[1]) @ b.tilt(t[2])
        dq = turn(hips_turn)
        place = b.head[self.pelvis] + b.left * hips[0] + b.fwd * hips[1] + b.up * hips[2]
        b.set(self.pelvis, dq, place)
        cq = turn(chest)
        for i, n in enumerate(self.spine):
            b.set(n, dq.slerp(cq, (i + 1) / len(self.spine)))
        if self.neck or self.head:
            hq = turn(head)
            for n in self.neck:
                b.set(n, cq.slerp(hq, 0.5))
            b.set(self.head, hq)
        miss = 0.0
        for i, leg in enumerate(self.legs):
            side, fwd, up, pitch, yaw = (feet or {}).get(i, (0.0, 0.0, 0.0, 0.0, 0.0))
            fq = b.yaw(yaw) @ b.pitch(pitch)
            pivot = leg["heel"] if pitch > 0 else leg["ball"]
            goal = pivot + fq @ (leg["ankle"] - pivot) + b.left * side + b.fwd * fwd + b.up * up
            miss = max(miss, b.limb(leg["upper"], leg["lower"], leg["end"], goal, (dq if not leg["front"] else cq) @ leg["pole"]))
            b.set(leg["end"], fq)
            if leg["toe"]:
                b.set(leg["toe"], b.yaw(yaw) @ (b.pitch(pitch) if pitch > 0 else b.pitch(0)))
        for s, arm in self.arms.items():
            how = (arms or {}).get(s, ("swing", 0.0, 9.0, 12.0))
            back = -b.fwd
            if how[0] == "swing":
                _, fw, out, elbow = how
                down = b.pitch(fw) @ (Quaternion((-b.up).cross(arm["out"]).normalized(), math.radians(out)) @ -b.up)
                b.aim(arm["upper"], arm["lower"], arm["hand"], cq @ down, cq @ (b.pitch(elbow) @ down))
                b.set(arm["hand"], b.turn(arm["lower"]))
            else:
                goal = Vector(how[1])
                if arm["collar"]:  # a raised arm lifts the shoulder with it
                    v = goal - b.at(arm["upper"])
                    high = math.degrees(math.asin(max(-1.0, min(1.0, v.normalized().dot(b.up))))) if v.length > 1e-6 else -90.0
                    b.set(arm["collar"], cq @ Quaternion(arm["out"].cross(b.up).normalized(), math.radians(max(0.0, min(24.0, (high + 5.0) * 0.3)))))
                pole = cq @ (back * 0.55 - b.up * 0.8 + arm["out"] * 0.45)
                miss = max(miss, b.limb(arm["upper"], arm["lower"], arm["hand"], goal, pole))
                b.set(arm["hand"], b.turn(arm["lower"]))
        return miss

    def drop(self, feet: Dict[int, Any], hips, hips_turn) -> float:
        """How far the hips must come down so that every standing leg can reach its foot."""
        b = self.b
        b.clear()
        dq = b.yaw(hips_turn[0]) @ b.pitch(-hips_turn[1]) @ b.tilt(hips_turn[2])
        b.set(self.pelvis, dq, b.head[self.pelvis] + b.left * hips[0] + b.fwd * hips[1] + b.up * hips[2])
        need = 0.0
        for i, leg in enumerate(self.legs):
            if i not in feet:
                continue
            side, fwd, up, pitch, yaw = feet[i]
            pivot = leg["heel"] if pitch > 0 else leg["ball"]
            goal = pivot + (b.yaw(yaw) @ b.pitch(pitch)) @ (leg["ankle"] - pivot) + b.left * side + b.fwd * fwd + b.up * up
            v = goal - b.base(leg["upper"]).translation
            flat = math.hypot(v.dot(b.fwd), v.dot(b.left))
            r = leg["reach"] * 0.994
            allowed = math.sqrt(max(0.0, r * r - flat * flat))
            need = max(need, -v.z - allowed)
        return need


# ------------------------------------------------------------------------------------------------------ movements
def _bm_gait_frame(st: _Stand, g: Dict[str, float], p: float, unit: float, hips_z: float):
    """Everything about the body at phase p (0-1) of one cycle: hips, chest, feet, arms."""
    stance, stride = g["stance"], g["stride"] * unit
    run = stance < 0.5
    feet, standing = {}, []
    for i, leg in enumerate(st.legs):
        q = (p + leg["phase"]) % 1.0
        x0 = stride * stance * 0.5 + unit * (0.0 if run else 0.012)
        if q <= stance:  # on the ground: goes back exactly as fast as the body goes forward
            fwd, up = x0 - stride * q, 0.0
            r = q / stance
            pitch = _bm_track(r, [(0, 4 if run else 17), (0.14, 0), (0.58, 0), (1, -52 if run else -44)])
            if st.four:
                pitch = _bm_track(r, [(0, 6), (0.15, 0), (0.7, 0), (1, -30)])
            standing.append(i)
        else:
            r = (q - stance) / (1 - stance)
            a, b, m = x0 - stride * stance, x0, -stride * (1 - stance)
            fwd = (2 * r ** 3 - 3 * r ** 2 + 1) * a + (r ** 3 - 2 * r ** 2 + r) * m + (3 * r ** 2 - 2 * r ** 3) * b + (r ** 3 - r ** 2) * m
            up = g["lift"] * unit * math.sin(math.pi * min(1.0, r ** 0.85)) ** 1.2
            if st.four:
                up, pitch = up * 0.8, _bm_track(r, [(0, -30), (0.35, -45), (0.8, 5), (1, 6)])
            else:
                pitch = _bm_track(r, [(0, -52 if run else -44), (0.45, -30 if run else -12), (0.85, 12 if not run else 6), (1, 4 if run else 17)])
        feet[i] = (0.0, fwd, up, pitch, 0.0)
    c, s = math.cos(2 * math.pi * p), math.sin(2 * math.pi * p)
    calm = 0.5 if st.four else 1.0
    bob = -math.cos(4 * math.pi * (p - stance / 2)) if run else -math.cos(4 * math.pi * (p - 0.05))
    hips = (g["sway"] * unit * s * calm, 0.0, hips_z + g["bob"] * unit * bob * calm)
    hips_turn = (g["yaw"] * c * calm, g["lean"] * (0.0 if st.four else 0.35), -2.6 * s * calm)
    chest = (-g["yaw"] * 1.1 * c * calm, 0.0 if st.four else g["lean"], 1.4 * s * calm)
    head = (0.0, g["nod"] + 1.5 * math.cos(4 * math.pi * p), 0.0)
    arms = {}
    for side in st.arms:
        k = -c if side == "L" else c
        arms[side] = ("swing", g["arm"] * k + (6 if run else 1) + (18 if g["elbow"] > 60 and not run else 0), 8.0 + (4 if run else 0),
                      g["elbow"] + 0.45 * g["arm"] * max(0.0, k))
    return hips, hips_turn, chest, head, feet, arms, standing


def _bm_gait(st: _Stand, style: str, cycle: int):
    """(phase -> pose arguments) for a style, with the hips low enough that no standing leg is overstretched."""
    g = dict(_BM_GAITS[style])
    legs = [leg["reach"] for leg in st.legs]
    unit = min(st.height, (sum(legs) / len(legs)) / 0.47)  # long or short legs decide the stride, not the hat
    z = -g["crouch"] * unit - 0.004 * unit
    for _ in range(4):
        need = 0.0
        for i in range(24):
            hips, ht, _c, _h, feet, _a, standing = _bm_gait_frame(st, g, i / 24, unit, z)
            need = max(need, st.drop({k: feet[k] for k in standing}, hips, ht))
        if need < 1e-4:
            break
        z -= need + 2e-4
    return (lambda p: _bm_gait_frame(st, g, p % 1.0, unit, z)[:6]), g["stride"] * unit, z


def _bm_idle(st: _Stand, p: float, amount: float = 1.0):
    s, c = math.sin(2 * math.pi * p), math.cos(2 * math.pi * p)
    b = math.sin(4 * math.pi * p)  # two breaths per loop
    u = st.height
    hips = (0.010 * u * s * amount, 0.0, -0.006 * u - 0.0025 * u * (1 + b) * amount)
    turn, chest = (1.2 * s * amount, 0.0, -0.9 * s * amount), (-0.6 * s * amount, 1.0 - 1.6 * b * amount, 0.6 * s * amount)
    head = (2.0 * math.sin(2 * math.pi * p + 0.9) * amount, 0.8 * b * amount, 0.0)
    arms = {k: ("swing", 1.0 + 1.3 * b * amount, 8.0 + 0.8 * b * amount, 13.0 + 2.0 * c * amount) for k in st.arms}
    return hips, turn, chest, head, {}, arms


def _bm_blend(a, b, t: float):
    """Between two poses given as numbers (hips, turns, feet, arms of the same kind)."""
    if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)) and len(a) == len(b):
        if a and isinstance(a[0], str) and a[0] != b[0]:
            return b if t >= 0.5 else a
        return tuple(_bm_blend(x, y, t) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a + (b - a) * t
    return b if t >= 0.5 else a


def _bm_point(st: _Stand, value, default=None):
    """'Cup' (an object) or [x, y, z] in the world -> a point in the skeleton's own space."""
    if value is None:
        return default
    if isinstance(value, str):
        ob = bpy.data.objects.get(value)
        if ob is None:
            raise KeyError(value)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        c = sum((Vector(k) for k in ev.bound_box), Vector()) / 8 if ob.type in ("MESH", "CURVE", "FONT", "SURFACE", "META") else Vector()
        value = ev.matrix_world @ c
    return st.b.arm.matrix_world.inverted() @ Vector(value)


_BM_HANDS = ("hang", "hip", "chest", "head", "up", "side", "front", "back", "wave")
_BM_POSE_KEYS = {"frame", "hold", "hips", "turn", "lean", "tilt", "twist", "head", "look_at", "hand_L", "hand_R", "foot_L", "foot_R", "ease", "sit",
                 "take_L", "take_R", "drop_L", "drop_R"}
_BM_EVENTS = ("frame", "hold", "ease", "sit", "take_L", "take_R", "drop_L", "drop_R")


def _bm_named_hand(st: _Stand, side: str, word: str, hips, chest):
    """A usual place for the hand, as a point near the body."""
    b, arm = st.b, st.arms[side]
    out, u = arm["out"], st.height
    sh = b.head[arm["upper"]] + b.left * hips[0] + b.fwd * hips[1] + b.up * hips[2]
    r = arm["len"]
    pelvis = b.head[st.pelvis] + b.left * hips[0] + b.fwd * hips[1] + b.up * hips[2]
    if word == "hip":
        return pelvis + out * 0.105 * u + b.up * 0.035 * u + b.fwd * 0.02 * u
    if word == "chest":
        return sh - out * 0.09 * u + b.fwd * 0.12 * u - b.up * 0.07 * u
    if word == "head":
        return b.head[st.head] + b.up * 0.07 * u + out * 0.075 * u + b.fwd * 0.02 * u if st.head else sh + b.up * r * 0.6
    if word == "up":
        return sh + b.up * r * 0.96 + out * r * 0.12
    if word == "side":
        return sh + out * r * 0.97 - b.up * r * 0.08
    if word == "back":
        return pelvis - b.fwd * 0.1 * u + out * 0.03 * u + b.up * 0.03 * u
    return sh + b.fwd * r * 0.95 - b.up * r * 0.05  # front


def _bm_spec(st: _Stand, k: Dict[str, Any], prev: Dict[str, Any]) -> Dict[str, Any]:
    """One pose written by a person or an AI -> numbers. What is not said stays as it was."""
    bad = [x for x in k if x not in _BM_POSE_KEYS]
    if bad:
        raise ValueError(f"unknown pose words {bad}; known: {sorted(_BM_POSE_KEYS)}")
    out = {**prev, **{x: v for x, v in k.items() if x not in _BM_EVENTS}}
    if "sit" in k and k["sit"] is not None:  # seat height in metres
        thigh = (st.b.head[st.legs[0]["lower"]] - st.b.head[st.legs[0]["upper"]]).length
        hip = st.b.head[st.legs[0]["upper"]].z - st.ground
        seat = float(k["sit"]) if not isinstance(k["sit"], bool) else st.height * 0.26
        out["hips"] = [0.0, -thigh * 0.92, seat + 0.045 * st.height - hip]
    return out


def _bm_step_round(st: _Stand, a: float, b: float, t: float) -> Dict[int, Any]:
    """Feet that follow a turn of the body from heading a to b: one after the other, lifted, never sliding."""
    out = {}
    if st.four:
        return {i: (0.0,) * 5 for i in range(len(st.legs))}
    way = b - a
    pairs = max(1, int(math.ceil(abs(way) / 75.0)))
    x = min(max(t, 0.0), 1.0) * pairs
    done, part = min(int(x), pairs - 1), x - min(int(x), pairs - 1)
    axis = st.b.head[st.pelvis]
    for i, leg in enumerate(st.legs):
        first = (leg["side"] == "R") == (way > 0)  # the foot on the side of the turn opens it
        r = min(1.0, max(0.0, (part - (0.0 if first else 0.5)) / 0.5))
        h = a + way * (done + _bm_smooth(r)) / pairs
        up = 0.035 * st.height * math.sin(math.pi * r) if abs(way) > 1e-3 else 0.0
        arm = leg["ball"] - axis
        off = st.b.yaw(h) @ arm - arm
        out[i] = (off.dot(st.b.left), off.dot(st.b.fwd), up, 0.0, h)
    return out


def _bm_gaze(st: _Stand, s: Dict[str, Any], hips, lean: float, turn: float):
    """(turn away from the hips' heading, nod) that would look straight at look_at, in degrees; nod down is positive."""
    b = st.b
    eye = b.head[st.head] + b.up * 0.04 * st.height + b.left * hips[0] + b.fwd * (hips[1] + 0.42 * st.height * math.sin(math.radians(lean))) + b.up * hips[2]
    v = _bm_point(st, s["look_at"]) - eye
    # positive yaw turns the left side forward, which looks to the right: the sign flips here
    side = (-math.degrees(math.atan2(v.dot(b.left), v.dot(b.fwd))) - turn + 180.0) % 360.0 - 180.0
    return side, -math.degrees(math.atan2(v.dot(b.up), max(1e-6, math.hypot(v.dot(b.left), v.dot(b.fwd)))))


def _bm_numbers(st: _Stand, s: Dict[str, Any], frame: float, fps: float):
    def num(key, n):
        v = s.get(key)
        if v is None:
            return (0.0,) * n
        v = [v] if isinstance(v, (int, float)) else list(v)
        return tuple(float(x) for x in (v + [0.0] * n)[:n])
    hips, turn = num("hips", 3), num("turn", 1)[0]
    lean, tilt, twist = num("lean", 1)[0], num("tilt", 1)[0], num("twist", 1)[0]
    hips = (hips[0], hips[1], hips[2] - 0.004 * st.height)
    ht, chest = (turn, lean * 0.4, tilt * 0.4), (turn + twist, lean, tilt)
    hd = num("head", 3)
    head = (turn + twist * 0.6 + hd[0], hd[1], hd[2])
    if s.get("look_at") is not None and st.head:
        side, nod = _bm_gaze(st, s, hips, lean, turn)
        if s.get("twist") is None:  # far to the side the chest comes along, as in life
            twist = math.copysign(min(28.0, max(0.0, abs(side) - 25.0) * 0.45), side)
            chest = (turn + twist, lean, tilt)
        neck = max(-58.0, min(58.0, side - twist))
        room = math.sqrt(max(0.15, 1.0 - (neck / 85.0) ** 2))  # a neck turned far cannot also bend far
        head = (turn + twist + neck, max(-44.0 * room, min(52.0 * room, nod)), 0.0)
    feet = {}
    for i, leg in enumerate(st.legs):
        f = num("foot_" + leg["side"], 5) if not leg["front"] else (0.0,) * 5
        feet[i] = f
    arms = {}
    for side in st.arms:
        h = s.get("hand_" + side)
        if h is None or h == "hang":
            arms[side] = ("swing", 1.0 - lean * 0.6, 8.0, 14.0)
        elif h == "wave":
            top = _bm_named_hand(st, side, "up", hips, chest)
            sw = math.sin(2 * math.pi * 1.8 * frame / fps)
            arms[side] = ("reach", tuple(top - st.b.up * 0.05 * st.height + st.arms[side]["out"] * (0.07 + 0.075 * sw) * st.height))
        elif isinstance(h, dict):  # hanging, but swung: {"swing": 40, "out": 15, "elbow": 60}
            arms[side] = ("swing", float(h.get("swing", 0.0)), float(h.get("out", 8.0)), float(h.get("elbow", 14.0)))
        elif isinstance(h, str) and h in _BM_HANDS:
            arms[side] = ("reach", tuple(_bm_named_hand(st, side, h, hips, chest)))
        else:
            arms[side] = ("reach", tuple(_bm_point(st, h)))
    return [hips, ht, chest, head, feet, arms]


def _bm_hold(arm, st: _Stand, poses: List[Dict[str, Any]], f0: int) -> List[Dict[str, Any]]:
    """Things that a hand takes and lets go: no jump at the moment of the grip, and the thing stays where it is dropped."""
    scene = bpy.context.scene
    keep = scene.frame_current
    done = []

    def fixed(ob, path, frames):
        for fc in _iter_action_fcurves(ob.animation_data.action):
            if fc.data_path == path:
                for kp in fc.keyframe_points:
                    if round(kp.co.x) in frames:
                        kp.interpolation = "CONSTANT"
    for side in "LR":
        rows = sorted((int(p.get("frame", f0)), p.get("take_" + side), p.get("drop_" + side)) for p in poses if p.get("take_" + side) or p.get("drop_" + side))
        for i, (f, take, _d) in enumerate(rows):
            if not take:
                continue
            ob = bpy.data.objects[take]
            hand = st.arms[side]["hand"]
            for c in [c for c in ob.constraints if c.name == f"KIT_Hold_{side}"]:
                ob.constraints.remove(c)
            scene.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            grip = arm.matrix_world @ arm.evaluated_get(dg).pose.bones[hand].matrix
            con = ob.constraints.new("CHILD_OF")
            con.name, con.target, con.subtarget = f"KIT_Hold_{side}", arm, hand
            con.inverse_matrix = grip.inverted()
            path = f'constraints["{con.name}"].influence'
            for fr, v in ((min(f0, f - 1), 0.0), (f, 1.0)):
                con.influence = v
                con.keyframe_insert("influence", frame=fr)
            end = next((r[0] for r in rows[i + 1:] if r[2] or r[1]), None)
            frames = {min(f0, f - 1), f}
            if end is not None:
                scene.frame_set(end)
                dg = bpy.context.evaluated_depsgraph_get()
                place = arm.matrix_world @ arm.evaluated_get(dg).pose.bones[hand].matrix @ con.inverse_matrix @ ob.matrix_basis
                ob.rotation_mode = "QUATERNION"
                for path2 in ("location", "rotation_quaternion"):
                    ob.keyframe_insert(path2, frame=end - 1)
                loc, rot, _s = place.decompose()
                ob.location, ob.rotation_quaternion = loc, rot
                for path2 in ("location", "rotation_quaternion"):
                    ob.keyframe_insert(path2, frame=end)
                    fixed(ob, path2, {end - 1, end})
                con.influence = 0.0
                con.keyframe_insert("influence", frame=end)
                frames.add(end)
            fixed(ob, path, frames)
            done.append({"object": ob.name, "hand": side, "from": f, "to": end})
    scene.frame_set(keep)
    return done


def _bm_arc(b: _Body, arm, sh, p1, p2, t: float):
    """The way of a hand from one place to another: a curve around the shoulder, in front of the body, never through it."""
    a, z = Vector(p1) - sh, Vector(p2) - sh
    r = _bm_lerp(a.length, z.length, t)
    if a.length < 1e-6 or z.length < 1e-6:
        return Vector(p1).lerp(Vector(p2), t)
    a.normalize()
    z.normalize()

    def between(u, v, k):
        ang = math.acos(max(-1.0, min(1.0, u.dot(v))))
        if ang < 1e-4 or math.sin(ang) < 1e-4:
            return u.lerp(v, k).normalized()
        return ((u * math.sin((1 - k) * ang) + v * math.sin(k * ang)) / math.sin(ang)).normalized()
    half = a + z
    half = half.normalized() if half.length > 0.35 else None
    front = (b.fwd * 0.75 + arm["out"] * 0.65).normalized()
    if half is None or half.dot(-arm["out"]) > 0.45 or half.dot(-b.fwd) > 0.6:
        # both halves have the length they need, so the hand does not rush through one of them
        l1, l2 = math.acos(max(-1.0, min(1.0, a.dot(front)))), math.acos(max(-1.0, min(1.0, front.dot(z))))
        cut = l1 / max(1e-6, l1 + l2)
        d = between(a, front, t / cut) if t < cut else between(front, z, (t - cut) / max(1e-6, 1 - cut))
    else:
        d = between(a, z, t)
    return sh + d * r


def _bm_apply(arm, name: str):
    if not arm.animation_data:
        arm.animation_data_create()
    act = bpy.data.actions.get(name)
    if act is not None:
        bpy.data.actions.remove(act)  # a new take replaces the old one
    act = bpy.data.actions.new(name=name)
    act.use_fake_user = True
    arm.animation_data.action = act
    return act


def _bm_smooth_curves(act, linear=()):
    for fc in _iter_action_fcurves(act):
        for kp in fc.keyframe_points:
            if fc.data_path in linear:
                kp.interpolation = "LINEAR"
            else:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"


def _bm_ground(arm, body: _Body) -> float:
    """Height of the soles in the skeleton's own space, from the rest pose (the figure may stand anywhere right now)."""
    if "kit_ground" in arm:
        return float(arm["kit_ground"])
    probe = [n for r in ("foot.L", "foot.R", "toe.L", "toe.R", "foot.F.L", "foot.F.R") for n in body.roles.get(r, [])]
    low = min([min(body.head[n].z, body.tail[n].z) for n in (probe or body.order)] or [0.0])
    for ob in arm.children:  # skinned meshes that hang on the skeleton: their rest place does not move with a pose
        if ob.type == "MESH" and len(ob.data.vertices) and any(m.type == "ARMATURE" and m.object == arm for m in ob.modifiers):
            m = ob.matrix_parent_inverse @ ob.matrix_basis
            z = min((m @ v.co).z for v in ob.data.vertices)
            if abs(z - low) < 0.12 * max(1e-6, max(t.z for t in body.tail.values()) - low):
                low = min(low, z)
    return low


def _bm_body_motion(arm, motion: str, clip_name: str, frame_start: int, frame_end: Optional[int], style: str = "normal",
                    to: Optional[List[float]] = None, start: Optional[List[float]] = None, poses: Optional[List[Dict[str, Any]]] = None,
                    loop: Optional[bool] = None) -> Dict[str, Any]:
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    body = _Body(arm)
    low = _bm_ground(arm, body)
    st = _Stand(body, low)
    if len(st.legs) < 2 or not st.pelvis:
        return {"error": "this skeleton has no legs that can be recognised", "found": {k: v for k, v in body.roles.items()},
                "next": "usual names help: pelvis, spine, neck, head, thigh.L, calf.L, foot.L, upperarm.L, forearm.L, hand.L (or rig_build_armature(preset='humanoid')); "
                        "for snakes, tails and floating things use overlapping_wave or floating_idle"}
    if style not in _BM_GAITS:
        return {"error": f"unknown style '{style}'", "styles": list(_BM_GAITS)}
    loose = [o.name for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)
             and _attach_to_armature(o, arm)]  # a skin that is not attached tears when the skeleton travels
    act = _bm_apply(arm, clip_name)
    out: Dict[str, Any] = {"armature": arm.name, "action": act.name, "motion_type": motion, "legs": len(st.legs), "arms": len(st.arms)}
    if loose:
        out["attached"] = loose
    last: Dict[str, Any] = {}
    f0 = int(frame_start)
    miss = 0.0

    if motion in ("walk", "run", "sneak"):
        look = {"run": "run" if style == "normal" else style, "sneak": "sneaky"}.get(motion, style)
        cycle = max(8, int(round(_BM_GAITS[look]["frames"] * fps / 24.0 / 4.0)) * 4)
        shape, stride, hips_z = _bm_gait(st, look, cycle)
        scale = arm.matrix_world.to_scale()[2]
        if to is not None:
            a = Vector(start) if start is not None else arm.matrix_world.translation.copy()
            z = Vector(to)
            way = Vector((z.x - a.x, z.y - a.y, 0.0))
            if way.length < 1e-4:
                return {"error": "start and to are the same place"}
            steps = way.length / (stride * scale)
            n = max(1, int(round(steps * cycle)))
            if frame_end is not None and int(frame_end) > f0:  # the shot decides the time: the steps get quicker or slower
                n = int(frame_end) - f0
            fwd_w = (arm.matrix_world.to_3x3() @ body.fwd)
            turn = math.atan2(way.y, way.x) - math.atan2(fwd_w.y, fwd_w.x)
            arm.rotation_mode = "XYZ"
            arm.rotation_euler.z += turn
            par = arm.parent.matrix_world.inverted() if arm.parent else Matrix.Identity(4)
            for f, q in ((f0, a), (f0 + n, Vector((z.x, z.y, z.z if len(to) > 2 else a.z)))):
                arm.location = par @ q
                arm.keyframe_insert("location", frame=f, group="Travel")
            for f in range(n + 1):
                miss = max(miss, st.pose(*shape(steps * f / n)))
                body.key(f0 + f, last)
            _bm_smooth_curves(act, linear=("location",))
            speed = way.length / (n / fps)
            natural = stride * scale / (cycle / fps)
            out.update({"frames": [f0, f0 + n], "travel_m": round(way.length, 3), "speed_m_s": round(speed, 2), "steps": round(steps * 2, 1)})
            if not 0.7 < speed / natural < 1.4:
                out["warning"] = f"{speed:.2f} m/s is far from this style's {natural:.2f} m/s: change the frames, the distance or the style"
        else:
            whole = (int(frame_end) - f0) if frame_end is not None and int(frame_end) > f0 else cycle
            loops = max(1, int(round(whole / cycle)))
            step = 1 if whole / loops < 20 else 2
            marks = sorted({f for f in range(0, whole + 1, step)} | {whole})
            for f in marks:
                miss = max(miss, st.pose(*shape((loops * f / whole) % 1.0 if f < whole else 0.0)))
                body.key(f0 + f, last)
            _bm_smooth_curves(act)
            out.update({"frames": [f0, f0 + whole], "cycles": loops, "loop_closed": True, "metres_per_cycle": round(stride * scale, 3),
                        "speed_m_s": round(stride * scale * loops / (whole / fps), 2),
                        "note": "walks on the spot (for games); to=[x, y, z] makes it really go there"})
        out["style"] = look
    elif motion == "idle":
        whole = (int(frame_end) - f0) if frame_end is not None and int(frame_end) > f0 else int(round(4 * fps))
        for f in sorted(set(range(0, whole + 1, 4)) | {whole}):
            miss = max(miss, st.pose(*_bm_idle(st, (f / whole) % 1.0 if f < whole else 0.0)))
            body.key(f0 + f, last)
        _bm_smooth_curves(act)
        out.update({"frames": [f0, f0 + whole], "loop_closed": True})
    else:
        u = st.height
        if motion == "jump":
            k = fps / 24.0
            h = {"tired": 0.10, "heavy": 0.10, "cartoon": 0.42}.get(style, 0.16) * u
            air = 2 * math.sqrt(2 * h / 9.81) * fps if u < 5 else 14 * k
            a, b = 12 * k, 12 * k + 6 * k
            poses = [{"frame": 0}, {"frame": a, "hips": [0, -0.03 * u, -0.17 * u], "lean": 32, "head": [0, -8, 0], "hand_L": {"swing": -48, "elbow": 12}, "hand_R": {"swing": -48, "elbow": 12}},
                     {"frame": b, "hips": [0, 0.02 * u, 0.055 * u], "lean": 4, "hand_L": {"swing": 100, "out": 14, "elbow": 18}, "hand_R": {"swing": 100, "out": 14, "elbow": 18}, "foot_L": [0, 0, 0, -48], "foot_R": [0, 0, 0, -48]},
                     {"frame": b + air / 2, "hips": [0, 0.02 * u, h + 0.02 * u], "lean": 10, "hand_L": {"swing": 150, "out": 24, "elbow": 14}, "hand_R": {"swing": 150, "out": 24, "elbow": 14},
                      "foot_L": [0, 0, h + 0.05 * u, -20], "foot_R": [0, 0, h + 0.05 * u, -20], "ease": "out"},
                     {"frame": b + air, "hips": [0, 0, 0.0], "lean": 8, "foot_L": [0, 0, 0, -12], "foot_R": [0, 0, 0, -12], "hand_L": {"swing": 40, "out": 28, "elbow": 35}, "hand_R": {"swing": 40, "out": 28, "elbow": 35}, "ease": "in"},
                     {"frame": b + air + 5 * k, "hips": [0, -0.02 * u, -0.15 * u], "lean": 28, "foot_L": [0, 0, 0, 0], "foot_R": [0, 0, 0, 0], "ease": "out"},
                     {"frame": b + air + 18 * k, "hips": [0, 0, 0], "lean": 0, "head": [0, 0, 0], "hand_L": "hang", "hand_R": "hang"}]
            poses = [{**p, "frame": f0 + int(round(p["frame"]))} for p in poses]
        elif motion == "sit":
            k = fps / 24.0
            poses = [{"frame": 0}, {"frame": 9 * k, "lean": 26, "hips": [0, -0.05 * u, -0.05 * u], "head": [0, 8, 0]},
                     {"frame": 26 * k, "sit": True, "lean": 24, "hand_L": [0, 0, 0], "hand_R": [0, 0, 0]}, {"frame": 36 * k, "sit": True, "lean": -4, "head": [0, 0, 0]}]
            thigh = body.head[st.legs[0]["lower"]] - body.head[st.legs[0]["upper"]]
            for p in poses:  # hands rest on the thighs
                for s in "LR":
                    if "hand_" + s in p and s in st.arms:
                        o = st.arms[s]["out"]
                        w = body.head[st.pelvis] - body.fwd * thigh.length * 0.92 + body.fwd * thigh.length * 0.72 + o * 0.075 * u
                        w.z = st.ground + 0.26 * u + 0.10 * u
                        p["hand_" + s] = list(arm.matrix_world @ w)
                p["frame"] = f0 + int(round(p["frame"]))
        elif motion == "wave":
            n = (int(frame_end) - f0) if frame_end is not None and int(frame_end) > f0 else int(2.6 * fps)
            poses = [{"frame": f0}, {"frame": f0 + int(0.55 * fps), "hand_R": "wave", "tilt": 3, "head": [0, -4, 4]},
                     {"frame": f0 + n - int(0.6 * fps), "hand_R": "wave"}, {"frame": f0 + n, "hand_R": "hang", "tilt": 0, "head": [0, 0, 0]}]
        if not poses:
            bpy.data.actions.remove(act)
            return {"error": "motion_type 'poses' needs poses=[{'frame': 1, ...}, {'frame': 24, 'hand_R': 'SM_Cup', 'look_at': 'SM_Cup', 'lean': 15}]",
                    "words": sorted(_BM_POSE_KEYS), "hands": list(_BM_HANDS)}
        rows, prev = [], {}
        try:
            for k in poses:
                prev = _bm_spec(st, k, prev)
                rows.append((int(k.get("frame", rows[-1][0] + 12 if rows else f0)), int(k.get("hold", 0)), str(k.get("ease", "smooth")), dict(prev)))
                _bm_numbers(st, prev, 0, fps)
                for s in "LR":
                    if k.get("take_" + s) and (k["take_" + s] not in bpy.data.objects or s not in st.arms):
                        raise KeyError(k["take_" + s])
        except KeyError as exc:
            bpy.data.actions.remove(act)
            return {"error": f"object {exc} not found: a hand or the eyes should go there"}
        except (ValueError, TypeError) as exc:
            bpy.data.actions.remove(act)
            return {"error": str(exc)}
        rows.sort(key=lambda r: r[0])
        a, z = rows[0][0], rows[-1][0] + rows[-1][1]
        stands, now = [], 0.0  # where the feet point in every pose: they stay planted for a small turn and step round for a big one
        for r in rows:
            v = r[3].get("turn")
            v = float((v[0] if isinstance(v, (list, tuple)) else v) or 0.0)
            now = v if abs(v - now) > 32.0 else now
            stands.append(now)
        far: Dict[str, float] = {}
        for f in sorted(set(range(a, z + 1, 1 if z - a <= 150 else 2)) | {z} | {r[0] for r in rows} | {r[0] + r[1] for r in rows}):
            i = max(j for j, r in enumerate(rows) if r[0] <= f)
            f1, hold, _e, s1 = rows[i]
            if i + 1 < len(rows) and f > f1 + hold:
                f2, _h, ease, s2 = rows[i + 1]
                t = (f - f1 - hold) / max(1e-6, f2 - f1 - hold)
                t = {"in": t * t, "out": 1 - (1 - t) ** 2, "linear": t}.get(ease, _bm_smooth(t))
                p1, p2 = _bm_numbers(st, s1, f, fps), _bm_numbers(st, s2, f, fps)
            else:
                t, p1 = 0.0, _bm_numbers(st, s1, f, fps)
                p2 = p1
            legs_ok = [_bm_blend(x, y, t) for x, y in zip(p1[:4], p2[:4])]
            feet = {n: _bm_blend(p1[4][n], p2[4][n], t) for n in p1[4]}
            round_ = _bm_step_round(st, stands[i], stands[min(i + 1, len(rows) - 1)] if t > 0 else stands[i], t)
            feet = {n: tuple(x + y for x, y in zip(feet[n], round_[n])) for n in feet}
            arms: Dict[str, Any] = {}
            for s in st.arms:
                x, y = p1[5][s], p2[5][s]
                if t <= 1e-6 or t >= 1 - 1e-6 or (x[0] == "swing" and y[0] == "swing"):
                    arms[s] = _bm_blend(x, y, t)
                    continue
                ends = []
                for how in (x, y):  # hanging hands are places too
                    if how[0] == "reach":
                        ends.append(Vector(how[1]))
                        continue
                    st.pose(legs_ok[0], legs_ok[1], legs_ok[2], legs_ok[3], feet, {s: how})
                    ends.append(body.at(st.arms[s]["hand"]))
                st.pose(legs_ok[0], legs_ok[1], legs_ok[2], legs_ok[3], feet, {})
                arms[s] = ("reach", tuple(_bm_arc(body, st.arms[s], body.at(st.arms[s]["upper"]), ends[0], ends[1], t)))
            gap = st.pose(legs_ok[0], legs_ok[1], legs_ok[2], legs_ok[3], feet, arms)
            if any(r[0] <= f <= r[0] + r[1] for r in rows):
                far[str(f)] = max(far.get(str(f), 0.0), gap)
            body.key(f, last)
        _bm_smooth_curves(act)
        worst = {k: round(v, 3) for k, v in far.items() if v > 0.02 * u}
        out.update({"frames": [a, z], "poses": len(rows)})
        held = _bm_hold(arm, st, poses, a)
        if held:
            out["holds"] = held
        told = []
        if worst:
            told.append(f"out of reach by this many metres at frames {worst}: move the figure closer, lean more or move the hips")
        for f, _h, _e, s in rows:
            if s.get("look_at") is not None and st.head:
                n = [float(x) for x in ([s["hips"]] if isinstance(s.get("hips"), (int, float)) else list(s.get("hips") or []))] + [0.0] * 3
                now = float((s.get("turn") if not isinstance(s.get("turn"), (list, tuple)) else s["turn"][0]) or 0.0)
                side, _nod = _bm_gaze(st, s, n[:3], 0.0, now)
                if abs(side) > 95.0:
                    told.append(f"frame {f}: look_at is {abs(side):.0f} degrees away from where the body faces, no neck turns that far: "
                                f"add \"turn\": {now + side:.0f} to this pose (the feet step round by themselves) or put the thing in front")
        if told:
            out["warning"] = "; ".join(dict.fromkeys(told))
    out["fcurves"] = len(list(_iter_action_fcurves(act)))
    out["bones_keyed"] = len([k for k in last if k != "_moved"])
    return out


# ------------------------------------------------------------------------------------ a skeleton that fits the figure
def _bm_points(meshes, n: int = 40000):
    """Evenly spread points on the surface: works the same for 200 or 200 000 faces."""
    import numpy as np
    dg = bpy.context.evaluated_depsgraph_get()
    tri = []
    for ob in meshes:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        co = np.empty(len(me.vertices) * 3, dtype=np.float64)
        me.vertices.foreach_get("co", co)
        mw = np.array(ob.matrix_world)
        co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
        ix = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("vertices", ix)
        tri.append(co[ix.reshape(-1, 3)])
        ev.to_mesh_clear()
    t = np.concatenate(tri)
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    rng = np.random.default_rng(3)
    pick = rng.choice(len(t), size=n, p=area / area.sum())
    r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
    a, b, c = t[pick, 0], t[pick, 1], t[pick, 2]
    return a * (1 - r1)[:, None] + b * (r1 * (1 - r2))[:, None] + c * (r1 * r2)[:, None]


def _bm_groups(v, gap: float):
    """Split sorted numbers where they leave a gap: [(low, high, count)]."""
    import numpy as np
    v = np.sort(v)
    if not len(v):
        return []
    cut = np.where(np.diff(v) > gap)[0]
    edges = [0, *(cut + 1), len(v)]
    return [(float(v[a]), float(v[b - 1]), int(b - a)) for a, b in zip(edges[:-1], edges[1:])]


def _bm_fit_humanoid(meshes) -> Dict[str, Any]:
    import numpy as np
    P = _bm_points(meshes)
    lo, hi = P.min(0), P.max(0)
    H = float(hi[2] - lo[2])
    cx = float((lo[0] + hi[0]) / 2)
    x, y, z = np.abs(P[:, 0] - cx), P[:, 1], (P[:, 2] - lo[2]) / H
    assumed = []

    def band(a, b, far=None):
        m = (z >= a) & (z < b)
        return m if far is None else m & (x < far)
    # crotch: the highest place where nothing is in the middle between two legs
    crotch = None
    for k in np.arange(0.62, 0.12, -0.01):
        m = band(k - 0.012, k + 0.012)
        if m.sum() > 20 and x[m].min() > 0.010 * H:
            g = _bm_groups(x[m], 0.03 * H)
            if g and g[0][0] < 0.12 * H:
                crotch = float(k)
                break
    if crotch is None:
        crotch = 0.47
        assumed.append("crotch height (the legs are not apart, a skirt or robe?)")
    leg_h = crotch

    def leg_at(k, w=0.02):
        m = band(k - w, k + w)
        g = _bm_groups(x[m], 0.03 * H)
        if not g:
            return 0.06 * H, 0.0, 0.05 * H
        a, b, _ = next((q for q in g if q[2] > 8), g[0])
        b = min(b, a + 0.24 * H)
        q = m & (x >= a) & (x <= b)
        return (a + b) / 2, float(np.median(y[q])), (b - a) / 2
    ank_z = min(0.16, max(0.03, leg_h * 0.10))
    ax, ay, _ = leg_at(ank_z + 0.02)
    foot = band(0.0, max(0.03, ank_z * 0.8)) & (x < ax + 0.16 * H)
    toe_y, heel_y = (float(np.quantile(y[foot], 0.004)), float(np.quantile(y[foot], 0.996))) if foot.sum() > 10 else (ay - 0.1 * H, ay + 0.04 * H)
    if ay - toe_y < 0.03 * H:
        toe_y = ay - 0.08 * H
    tx, _, _ = leg_at(max(0.04, crotch - 0.07))
    hip_z = crotch + 0.035
    knee_z = ank_z + 0.5 * (hip_z - ank_z)
    kx, ky, _ = leg_at(knee_z)
    # trunk: the group in the middle, slice by slice
    head_top = float(np.quantile(z[x < 0.12 * H], 0.9995))
    rows = []
    for k in np.arange(crotch + 0.05, head_top - 0.01, 0.0075):
        m = band(k - 0.0075, k + 0.0075)
        g = _bm_groups(x[m], 0.018 * H)
        if g:
            rows.append((float(k), g[0][1], len(g) > 1))
    # neck: the narrowest place that has something wider above it (the head) and below it (the shoulders)
    neck_z = neck_w = None
    for i, (k, w, _a) in enumerate(rows):
        above, below = [q[1] for q in rows[i + 1:]], [q[1] for q in rows[:i]]
        if above and below and max(above) > 1.12 * w and max(below) > 1.25 * w and k > crotch + 0.12 and (neck_w is None or w < neck_w):
            neck_z, neck_w = k, w
    apart = [w for k, w, more in rows if more and w < 0.24 * H and (neck_z is None or k < neck_z)]
    low_part = [w for k, w, more in rows if neck_z is None or k < neck_z - 0.03]
    wt = float(np.median(apart)) if apart else float(np.quantile(low_part, 0.25)) if low_part else 0.1 * H
    wt = min(max(wt, 0.05 * H), 0.24 * H)
    if neck_z is None:
        assumed.append("neck height (no narrow place found)")
    lid = neck_z if neck_z is not None else 0.88 * head_top
    edge = z[(x > wt * 0.8) & (x < wt * 1.05) & (z > crotch + 0.1) & (z < lid)]
    sh_top = float(np.quantile(edge, 0.985)) if len(edge) > 10 else lid - 0.03
    if neck_z is None:
        neck_z = min(head_top - 0.05, sh_top + 0.03)
    sh_top = min(sh_top, neck_z - 0.004)
    chm = band(sh_top - 0.09, sh_top - 0.03, wt)
    chest_y = float((np.quantile(y[chm], 0.03) + np.quantile(y[chm], 0.97)) / 2) if chm.sum() > 8 else 0.0
    # hand: the points farthest from the middle; then the middle line of the arm, and from it the shoulder
    below = z < neck_z
    far = below & (x > np.quantile(x[below], 0.9985))
    tip = np.array([x[far].mean(), y[far].mean(), z[far].mean() * H])
    S = np.array([wt * 0.95, chest_y, (sh_top - 0.03) * H])
    has_arms = tip[0] > wt * 1.25 and tip[2] > 0.15 * H and np.linalg.norm(tip - S) > 0.12 * H
    if has_arms:
        X = np.stack([x, y, z * H], 1)
        radius = 0.03 * H
        for _ in range(3):
            L = float(np.linalg.norm(tip - S))
            d = (tip - S) / L
            Q = X - S
            along = Q @ d
            side = np.linalg.norm(Q - along[:, None] * d, axis=1)

            def centre(t, wide=0.035):  # middle of the arm at this share of its length
                m = (np.abs(along - t * L) < wide * L) & (side < max(0.10 * L, 2.2 * radius)) & (x > wt * 0.95) & below
                return (Q[m].min(0) + Q[m].max(0)) / 2 + S if m.sum() > 12 else None
            mids = [c for c in (centre(t) for t in (0.3, 0.38, 0.46, 0.54, 0.62, 0.7)) if c is not None]
            if len(mids) < 3:
                break
            M = np.array(mids)
            axis = np.linalg.svd(M - M.mean(0))[2][0]
            axis = axis if axis @ d > 0 else -axis
            mm = (along > 0.3 * L) & (along < 0.6 * L) & (side < 0.10 * L) & below
            radius = float(np.median(np.linalg.norm((X[mm] - M.mean(0)) - ((X[mm] - M.mean(0)) @ axis)[:, None] * axis, axis=1))) if mm.sum() > 10 else radius
            # back along the arm until just outside the trunk, but not above the shoulder
            t1 = (wt + 0.45 * radius - M.mean(0)[0]) / min(-1e-6, -axis[0]) * -1.0
            new = M.mean(0) + axis * t1
            roof = sh_top * H - 0.85 * radius
            if new[2] > roof and axis[2] < -0.05:
                new = M.mean(0) + axis * ((roof - M.mean(0)[2]) / axis[2])
            new[0] = min(max(new[0], wt * 0.8), 0.24 * H)
            if np.linalg.norm(new - S) < 0.002 * H:
                S = new
                break
            S = new
        L = float(np.linalg.norm(tip - S))
        d = (tip - S) / L
        Q = X - S
        along = Q @ d
        side = np.linalg.norm(Q - along[:, None] * d, axis=1)
        elbow, wrist = centre(0.42), centre(0.76)
        elbow, wrist = S + d * 0.42 * L if elbow is None else elbow, S + d * 0.76 * L if wrist is None else wrist
    else:
        L = 0.42 * H
        d = np.array([math.sin(math.radians(35)), 0.0, -math.cos(math.radians(35))])
        elbow, wrist, tip = S + d * 0.42 * L, S + d * 0.76 * L, S + d * L
        assumed.append("arms (none stick out from the body)")
    sh_z = float(S[2]) / H
    head_guess = head_top
    pel = band(hip_z - 0.02, hip_z + 0.03, wt * 1.3)
    hip_y = float(np.median(y[pel])) if pel.sum() > 5 else ay

    def mid_y(k):
        m = band(k - 0.015, k + 0.015, wt)
        return float((np.quantile(y[m], 0.03) + np.quantile(y[m], 0.97)) / 2) if m.sum() > 10 else hip_y
    g0 = float(lo[2])
    zz = lambda k: g0 + k * H
    bones = [{"name": "root", "head": [cx, hip_y, g0], "tail": [cx, hip_y + 0.12 * H, g0], "use_deform": False},
             {"name": "pelvis", "head": [cx, hip_y, zz(hip_z)], "tail": [cx, mid_y(hip_z + 0.05), zz(hip_z + 0.05)], "parent": "root"}]
    a, b = hip_z + 0.05, max(hip_z + 0.12, sh_top - 0.005)
    prev = "pelvis"
    for i in range(3):
        k1, k2 = a + (b - a) * i / 3, a + (b - a) * (i + 1) / 3
        bones.append({"name": f"spine_0{i + 1}", "head": [cx, mid_y(k1), zz(k1)], "tail": [cx, mid_y(k2), zz(k2)], "parent": prev, "use_connect": True})
        prev = f"spine_0{i + 1}"
    base_y = mid_y(b)
    head_y = mid_y(min(0.97, neck_z + 0.05))
    neck_end = max(neck_z + 0.012, b + 0.02)
    bones += [{"name": "neck", "head": [cx, base_y, zz(b)], "tail": [cx, head_y, zz(neck_end)], "parent": prev, "use_connect": True},
              {"name": "head", "head": [cx, head_y, zz(neck_end)], "tail": [cx, head_y, zz(max(neck_end + 0.05, head_guess))], "parent": "neck", "use_connect": True}]
    for side, s in (("L", 1.0), ("R", -1.0)):
        w = lambda p: [cx + s * float(p[0]), float(p[1]), g0 + float(p[2])]
        bones += [
            {"name": f"clavicle.{side}", "head": [cx + s * 0.02 * H, base_y, zz(sh_z + 0.008)], "tail": w(S), "parent": "spine_03"},
            {"name": f"upperarm.{side}", "head": w(S), "tail": w(elbow), "parent": f"clavicle.{side}"},
            {"name": f"forearm.{side}", "head": w(elbow), "tail": w(wrist), "parent": f"upperarm.{side}", "use_connect": True},
            {"name": f"hand.{side}", "head": w(wrist), "tail": w(tip), "parent": f"forearm.{side}", "use_connect": True},
            {"name": f"thigh.{side}", "head": [cx + s * tx, hip_y, zz(hip_z)], "tail": [cx + s * kx, ky - 0.004 * H, zz(knee_z)], "parent": "pelvis"},
            {"name": f"calf.{side}", "head": [cx + s * kx, ky - 0.004 * H, zz(knee_z)], "tail": [cx + s * ax, ay, zz(ank_z)], "parent": f"thigh.{side}", "use_connect": True},
            {"name": f"foot.{side}", "head": [cx + s * ax, ay, zz(ank_z)], "tail": [cx + s * ax, ay + (toe_y - ay) * 0.66, g0 + 0.012 * H], "parent": f"calf.{side}", "use_connect": True},
            {"name": f"toe.{side}", "head": [cx + s * ax, ay + (toe_y - ay) * 0.66, g0 + 0.012 * H], "tail": [cx + s * ax, toe_y, g0 + 0.012 * H], "parent": f"foot.{side}", "use_connect": True}]
    share = lambda v: round(float(v), 3)
    return {"bones": bones, "measured": {"height_m": round(H, 3), "crotch": share(crotch), "knee": share(knee_z), "shoulder": share(sh_z), "neck": share(neck_z),
                                         "shoulder_width_m": round(2 * float(S[0]), 3), "arm_m": round(L, 3)}, "assumed": assumed}


def _bm_fit_quadruped(meshes) -> Dict[str, Any]:
    import numpy as np
    P = _bm_points(meshes)
    lo, hi = P.min(0), P.max(0)
    H = float(hi[2] - lo[2])
    cx, g0 = float((lo[0] + hi[0]) / 2), float(lo[2])
    x, y, z = np.abs(P[:, 0] - cx), P[:, 1], P[:, 2] - g0
    assumed = []
    # legs: the points near the ground fall into a front and a hind group
    leg = z < 0.22 * H
    gy = sorted(_bm_groups(y[leg], 0.05 * float(hi[1] - lo[1])), key=lambda q: -q[2])[:2]
    if len(gy) < 2:
        return {"error": "no two pairs of legs found near the ground: this does not look like an animal on four legs facing -Y"}
    front, hind = sorted(gy, key=lambda q: q[0])
    # belly: lowest height where the middle between the legs is filled
    between = (y > front[1]) & (y < hind[0]) & (x < 0.3 * float(x.max()))
    belly = float(np.quantile(z[between], 0.02)) if between.sum() > 20 else 0.45 * H
    back = float(np.quantile(z[between], 0.98)) if between.sum() > 20 else 0.75 * H

    def limb(yr, k, wide):
        m = (z > k * belly - 0.05 * belly) & (z < k * belly + 0.05 * belly) & (y > yr[0] - wide) & (y < yr[1] + wide)
        if m.sum() < 6:
            return None
        return float((np.quantile(x[m], 0.05) + np.quantile(x[m], 0.95)) / 2), float((np.quantile(y[m], 0.05) + np.quantile(y[m], 0.95)) / 2)
    bones, joints = [], {}
    span = float(hi[1] - lo[1])
    for tag, yr in (("hind", hind), ("front", front)):
        low, midl, upl = limb(yr, 0.12, 0), limb(yr, 0.5, 0.06 * span), limb(yr, 0.86, 0.10 * span)
        low = low or (0.08 * H, (yr[0] + yr[1]) / 2)
        midl, upl = midl or low, upl or midl or low
        joints[tag] = (low, midl, upl, float(yr[0]), float(yr[1]))
    hip = (joints["hind"][2][1], belly + 0.5 * (back - belly))
    sho = (joints["front"][2][1], belly + 0.45 * (back - belly))
    # head: everything before the front legs and above the belly
    ahead = (y < front[0] - 0.02 * span) & (z > belly * 0.9)
    if ahead.sum() > 30:
        nose = float(np.quantile(y[ahead], 0.01))
        far = ahead & (y < nose + 0.45 * (front[0] - nose) + 0.02 * span)
        hz = float((np.quantile(z[far], 0.05) + np.quantile(z[far], 0.95)) / 2)
        hy = float(np.quantile(y[far], 0.9))
    else:
        nose, hy, hz = float(lo[1]), float(lo[1]) + 0.12 * span, back
        assumed.append("head")
    behind = (y > hind[1] + 0.03 * span) & (z > 0.25 * belly)
    sy = back - 0.22 * (back - belly)
    bones += [{"name": "root", "head": [cx, (hip[0] + sho[0]) / 2, g0], "tail": [cx, (hip[0] + sho[0]) / 2 + 0.15 * span, g0], "use_deform": False},
              {"name": "pelvis", "head": [cx, hip[0] + 0.03 * span, g0 + sy], "tail": [cx, hip[0] - 0.05 * span, g0 + sy], "parent": "root"}]
    prev, a, b = "pelvis", hip[0] - 0.05 * span, sho[0]
    for i in range(3):
        bones.append({"name": f"spine_0{i + 1}", "head": [cx, a + (b - a) * i / 3, g0 + sy], "tail": [cx, a + (b - a) * (i + 1) / 3, g0 + sy], "parent": prev, "use_connect": True})
        prev = f"spine_0{i + 1}"
    m1 = [cx, (b + hy) / 2, g0 + (sy + hz) / 2]
    bones += [{"name": "neck_01", "head": [cx, b, g0 + sy], "tail": m1, "parent": prev, "use_connect": True},
              {"name": "neck_02", "head": m1, "tail": [cx, hy, g0 + hz], "parent": "neck_01", "use_connect": True},
              {"name": "head", "head": [cx, hy, g0 + hz], "tail": [cx, nose, g0 + hz], "parent": "neck_02", "use_connect": True}]
    if behind.sum() > 30:  # tail: follow the middle of the points away from the body
        ty = np.linspace(hip[0] + 0.03 * span, float(np.quantile(y[behind], 0.995)), 5)
        pts = [[cx, float(ty[0]), g0 + sy]]
        for k in range(1, 5):
            q = behind & (np.abs(y - ty[k]) < 0.6 * (ty[1] - ty[0]))
            pts.append([cx, float(ty[k]), g0 + (float(np.median(z[q])) if q.sum() > 4 else pts[-1][2] - g0)])
        for k in range(4):
            bones.append({"name": f"tail_0{k + 1}", "head": pts[k], "tail": pts[k + 1], "parent": "pelvis" if k == 0 else f"tail_0{k}", "use_connect": k > 0})
    for side, s in (("L", 1.0), ("R", -1.0)):
        low, midl, upl, y0, y1 = joints["hind"]
        at = lambda px, py, pz: [cx + s * float(px), float(py), g0 + float(pz)]
        hock = (midl[0], midl[1] + 0.25 * (y1 - midl[1]), 0.33 * belly)
        knee = (upl[0], upl[1] - 0.02 * span, 0.68 * belly)
        bones += [{"name": f"thigh.{side}", "head": at(upl[0], hip[0], hip[1]), "tail": at(*knee), "parent": "pelvis"},
                  {"name": f"calf.{side}", "head": at(*knee), "tail": at(*hock), "parent": f"thigh.{side}", "use_connect": True},
                  {"name": f"metatarsus.{side}", "head": at(*hock), "tail": at(low[0], low[1], 0.06 * belly), "parent": f"calf.{side}", "use_connect": True},
                  {"name": f"paw.{side}", "head": at(low[0], low[1], 0.06 * belly), "tail": at(low[0], y0, 0.02 * belly), "parent": f"metatarsus.{side}", "use_connect": True}]
        low, midl, upl, y0, y1 = joints["front"]
        elbow = (upl[0], sho[0] + 0.02 * span, 0.86 * belly)
        wrist = (midl[0], midl[1], 0.36 * belly)
        bones += [{"name": f"shoulder.{side}", "head": at(upl[0] * 0.6, sho[0] + 0.01 * span, sy), "tail": at(upl[0], sho[0], sho[1]), "parent": "spine_03"},
                  {"name": f"upperarm.{side}", "head": at(upl[0], sho[0], sho[1]), "tail": at(*elbow), "parent": f"shoulder.{side}"},
                  {"name": f"forearm.{side}", "head": at(*elbow), "tail": at(*wrist), "parent": f"upperarm.{side}", "use_connect": True},
                  {"name": f"frontpaw.{side}", "head": at(*wrist), "tail": at(low[0], y0, 0.02 * belly), "parent": f"forearm.{side}", "use_connect": True}]
    return {"bones": bones, "measured": {"height_m": round(H, 3), "belly_m": round(belly, 3), "back_m": round(back, 3), "length_m": round(span, 3)}, "assumed": assumed}


# ------------------------------------------------------------------------------------------------------------- wings
# swing of the wing at the shoulder in degrees, pace against a bird of that size, how far the body goes up and down
_BM_WINGS: Dict[str, Dict[str, float]] = {
    "normal": {"swing": 32, "pace": 1.0, "bob": 0.020},
    "fast": {"swing": 40, "pace": 1.6, "bob": 0.012},
    "slow": {"swing": 26, "pace": 0.6, "bob": 0.028},
    "hover": {"swing": 12, "pace": 0.4, "bob": 0.015},
    "glide": {"swing": 3, "pace": 0.25, "bob": 0.006},
}
_BM_LOOSE = ("tail", "cape", "cloak", "cloth", "skirt", "tabard", "scarf", "ribbon", "banner")


def _bm_wings(arm) -> Dict[str, List[List[str]]]:
    """Wing bones per side, from the shoulder outwards; bones at the same step (the fingers of a bat) go together."""
    out: Dict[str, List[List[str]]] = {}
    for b in arm.data.bones:
        low = b.name.lower()
        if "wing" not in low or re.search(r"(^|[._\- ])(ik|ctrl|control|pole|target|end)($|[._\- ])", low):
            continue
        step, p = 0, b.parent
        while p is not None:
            step += "wing" in p.name.lower()
            p = p.parent
        tip = b.tail_local.x if abs(b.tail_local.x) > 1e-6 else b.head_local.x
        rows = out.setdefault("L" if tip > 0 else "R", [])
        while len(rows) <= step:
            rows.append([])
        rows[step].append(b.name)
    return out


def _bm_fly(arm, clip_name: str, f0: int, frame_end: Optional[int], style: str) -> Dict[str, Any]:
    """Wing beats for anything with wing bones: down quicker than up, the outer wing trails behind, the body answers."""
    wings = _bm_wings(arm)
    if not wings:
        return {"error": "this skeleton has no wing bones", "next": "add them from the shoulder blade outwards, e.g. rig_build_armature(bones=[{\"name\": \"wing_01.L\", "
                "\"head\": [...], \"tail\": [...], \"parent\": \"spine_03\"}, {\"name\": \"wing_02.L\", ..., \"parent\": \"wing_01.L\"}, the same with .R])"}
    if style not in _BM_WINGS:
        return {"error": f"unknown style '{style}'", "styles": list(_BM_WINGS)}
    g = _BM_WINGS[style]
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    rest = {b.name: b.matrix_local.to_quaternion() for b in arm.data.bones}
    names = [n for rows in wings.values() for r in rows for n in r]
    span = 2 * max(abs(arm.data.bones[n].tail_local.x) for n in names) or 1.0
    size = arm.matrix_world.to_scale()[0] * span
    beat = min(fps / 6.0, 3.0 * max(size, 1e-3) ** -0.6 * g["pace"])  # small wings beat quicker; six pictures a beat at least
    n = int(frame_end) - f0 if frame_end is not None and int(frame_end) > f0 else max(6, int(round(fps / beat)))
    beats = max(1, int(round(n / fps * beat)))
    act = _bm_apply(arm, clip_name)
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    body = _Body(arm)
    lift = next((r for r in ("pelvis", "root") if body.roles.get(r)), None)
    lift = body.roles[lift][0] if lift else next(b.name for b in arm.data.bones if b.parent is None)
    legs = [(nm, k, s) for k, r in enumerate(("thigh", "calf")) for s, side in enumerate(("L", "R")) for nm in body.roles.get(f"{r}.{side}", [])]
    arms = [(nm, side) for side in ("L", "R") for nm in body.roles.get(f"upperarm.{side}", [])]
    loose = []
    for b in arm.data.bones:
        if any(w in b.name.lower() for w in _BM_LOOSE):
            step, p = 0, b.parent
            while p is not None and any(w in p.name.lower() for w in _BM_LOOSE):
                step, p = step + 1, p.parent
            loose.append((b.name, step))
    fwd, across, up = Vector((0, -1, 0)), Vector((1, 0, 0)), Vector((0, 0, 1))
    down = 0.42  # share of a beat that goes down

    def wave(t):
        """1 = wing up, -1 = wing down."""
        t %= 1.0
        return math.cos(math.pi * t / down) if t < down else -math.cos(math.pi * (t - down) / (1 - down))

    last: Dict[str, Any] = {}

    def turn(name, axis, deg, frame, more=None):
        q = Quaternion(axis, math.radians(deg))
        if more is not None:
            q = q @ Quaternion(more[0], math.radians(more[1]))
        q = rest[name].inverted() @ q @ rest[name]
        if name in last and last[name].dot(q) < 0:
            q.negate()
        last[name] = q.copy()
        pb = arm.pose.bones[name]
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = q
        pb.keyframe_insert("rotation_quaternion", frame=frame, group=name)

    marks = 12 * beats
    frames = sorted({int(round(f0 + n * k / marks)) for k in range(marks + 1)})
    high = 0.0
    for f in frames:
        t = (f - f0) / n * beats
        for side, rows in wings.items():
            s = 1.0 if side == "L" else -1.0
            for k, row in enumerate(rows):
                ang = g["swing"] * (wave(t) if k == 0 else 0.55 * wave(t - 0.13 * k))
                push = -(wave(t - 0.13 * k + 0.02) - wave(t - 0.13 * k - 0.02)) / 0.04 / 7.5  # over 0 on the way down: front edge low
                for i, nm in enumerate(row):
                    turn(nm, fwd, s * ang * (1.0 - 0.06 * i), f, (across, 0.22 * g["swing"] * push))
        bob = -math.cos(2 * math.pi * (t - 0.08))
        z = g["bob"] * span * bob
        high = max(high, abs(z))
        pb = arm.pose.bones[lift]
        pb.location = rest[lift].inverted() @ (up * z)
        pb.keyframe_insert("location", frame=f, group=lift)
        soft = min(1.0, 0.35 + g["swing"] / 40)
        for nm, k, s in legs:
            turn(nm, across, soft * (4.0 + 2.5 * k) * math.sin(2 * math.pi * (t - 0.22 - 0.10 * k - 0.05 * s)), f)
        for nm, side in arms:
            turn(nm, fwd, (1 if side == "L" else -1) * soft * 2.5 * math.sin(2 * math.pi * (t - 0.30)), f)
        for nm, k in loose:
            turn(nm, across, soft * (4.0 + 2.0 * k) * math.sin(2 * math.pi * (t - 0.30 - 0.12 * k)), f)
    _bm_smooth_curves(act)
    curves = list(_iter_action_fcurves(act))
    out = {"armature": arm.name, "action": act.name, "motion_type": "fly", "style": style, "frames": [f0, f0 + n], "beats": beats,
           "beats_per_second": round(beats * fps / n, 2), "wings": {k: sum(v, []) for k, v in wings.items()}, "up_and_down_m": round(high * size / span, 3),
           "loop_closed": all(abs(c.evaluate(f0) - c.evaluate(f0 + n)) <= 1e-3 for c in curves),
           "next": "to travel, afterwards: anim_object_motion(obj_name=<this skeleton>, motion=\"path\", points=[...])"}
    if len(wings) < 2:
        out["warning"] = f"wing bones only on side {list(wings)[0]}"
    return out


_BODY_TOOLS.update({"motion": _bm_body_motion, "fly": _bm_fly, "fit_humanoid": _bm_fit_humanoid, "fit_quadruped": _bm_fit_quadruped})
