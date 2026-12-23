"""OpenGL 3.3 offscreen renderer. Coordinates in mm, object ID in alpha."""

import sys

import moderngl as gl
import numpy as np

from host.ik.analysis import mobility
from host.simulation import camera
from host.simulation.assembly import assembly, hardware, reach, risks, spring_meshes
from host.simulation.camera import VIEWS

from .arrange import cast, local_frame, ray, shown
from .inspection import POST, SCREEN, thermal, torques
from .mechanics import inspect_pose

VERT = """#version 330
uniform mat4 vp;
uniform int mode;

in vec3 xyz;
in vec3 normal;
in vec4 paint;
in float part;
out vec3 pos;
out vec3 n;
out vec4 mat;
flat out float id;
void main(){
 pos=xyz; n=normal; mat=paint; id=part;

 gl_Position=vp*vec4(pos,1.);
}
"""
FRAG = """#version 330
in vec3 pos;
in vec3 n;
in vec4 mat;
flat in float id;
uniform int mode;
uniform float selected;
uniform vec3 eye;
uniform mat4 lightVP;
uniform sampler2D sun;
uniform bool shadows;
uniform vec4 cut;
uniform float hidden;
uniform vec3 back;
uniform bool ortho;
out vec4 color;
float shade(float incidence){
 if(!shadows) return 1.;
 vec3 at=(lightVP*vec4(pos,1.)).xyz*.5+.5;
 if(any(lessThan(at,vec3(0.))) || any(greaterThan(at,vec3(1.)))) return 1.;
 float bias=(.75+2.5*(1.-incidence))/10000.;
 float hits=0.;
 for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++){
  float z=texture(sun,at.xy+vec2(i,j)/vec2(textureSize(sun,0))).r;
  hits+=step(z+bias,at.z);
 }
 return 1.-.73*hits/9.;
}
void main(){
 float plane=dot(cut,vec4(pos,1.));
 if(mode!=2 && (plane>0. || id==hidden)) discard;
 if(mode==1) return;
 if(mode==2){
  vec2 p=pos.xy/50.;
  vec2 d=abs(fract(p-.5)-.5)/max(fwidth(p),vec2(.0001));
  float grid=1.-smoothstep(.1,1.,min(d.x,d.y));
  color=vec4(mix(vec3(.073,.112,.16),vec3(.14,.21,.27),grid)*shade(.83),0.);
 }
 else if(mode==3) color=vec4(mat.rgb,0.);
 else {
  vec3 N=normalize(n), V=normalize(eye-pos), L=normalize(vec3(-.55,.35,1.));
  if(dot(N,V)<0.) N=-N;
  float diff=max(dot(N,L),0.);
  vec3 H=normalize(V+L);
  float rough=clamp(1.-mat.w,.21,.92);
  float spec=pow(max(dot(N,H),0.),2./(rough*rough*.25));
  float fresnel=.04+.96*pow(1.-clamp(dot(V,H),0.,1.),5.);
  float rim=pow(1.-clamp(dot(N,V),0.,1.),3.);
  vec3 base=mat.rgb;
  if(mat.w==.25)base*=.98+.02*cos(pos.z*25.);
  if(mat.w>.55){
    vec3 R=reflect(-V,N);
    float band=smoothstep(.35,.8,R.z);
    base*=.88+.34*band+.08*cos(R.y*8.);
    if(mat.w<.7)base*=.98+.02*sin(dot(pos,vec3(3.,.1,2.)));
  }
  if(selected==id)base=vec3(1.,.52,.07);
  float vis=shade(diff);
  vec3 tint=mix(vec3(1.),base,step(.55,mat.w));
  vec3 rgb=base*(.39+.68*diff*vis+.12*N.z)+tint*(mat.w+fresnel)*spec*vis+vec3(.17,.26,.34)*rim;
  if(plane>-.65)rgb=mix(rgb,vec3(1.,.48,.13),.85);
  color=vec4(rgb,id/255.);
 // Tylna ściana widoczna przez przekrój to wnętrze materiału, więc rysujemy ją jako przecięcie.
 vec3 way=ortho ? back : V;
 float slope=dot(cut.xyz,way);
 if(dot(n,way)<0. && slope>1e-4){
  vec2 px=floor(gl_FragCoord.xy/4.);
  color.rgb=mix(mat.rgb,vec3(1.,.48,.13),mod(px.x+px.y,4.)<1. ? .85 : .45);
 }
 }
}
"""
# Kolor najtrudniejszego kierunku ruchu.
LEVELS = {"dobrze": (0.27, 0.9, 0.7), "ostrzeżenie": (1.0, 0.72, 0.2), "osobliwość": (1.0, 0.3, 0.3)}
MATERIAL = {
    "PETG": (0.07, 0.76, 0.69, 0.25),
    "Stal": (0.4, 0.49, 0.59, 0.9),
    "Aluminium": (0.73, 0.81, 0.88, 0.62),
    "Guma": (0.27, 0.31, 0.36, 0.045),
}


def finish(name):
    if name.startswith(("czop", "M4", "sprezyna", "pret", "os-", "os1")):
        return "Stal"
    if name.startswith(
        ("szczeka", "przewod", "kabel", "wiazka", "odgalezienie", "zasilanie", "chwytak_kabel")
    ):
        return "Guma"
    if name.startswith(("ramie", "przedramie", "platforma", "profil")):
        return "Aluminium"
    return "PETG"


AXES = (1.0, 0.36, 0.36), (0.4, 0.9, 0.45), (0.35, 0.65, 1.0)  # X, Y, Z
TRIAD_MM = 60.0


class Camera:
    def __init__(self):
        self.set("Perspektywa")

    def set(self, name):
        self.az, self.el, self.ortho = VIEWS[name]
        self.center = np.array([100.0, 0.0, 122.0])
        self.span = 690.0

    def basis(self):
        return camera.basis(self.az, self.el)

    def matrix(self, w, h):
        basis = self.basis()
        half = self.span / 2 * max(1, h / w)
        eye = self.center + basis[2] * half * 2.7
        view = np.eye(4)
        view[:3, :3] = basis
        view[:3, 3] = -basis @ eye
        if self.ortho:
            proj = np.diag([h / w / half, 1 / half, -1 / 5000, 1.0])
        else:
            near, far = 2.0, 10000.0
            proj = np.array(
                [
                    [2.7 * h / w, 0, 0, 0],
                    [0, 2.7, 0, 0],
                    [0, 0, -(far + near) / (far - near), -2 * near * far / (far - near)],
                    [0, 0, -1, 0],
                ]
            )
        return proj @ view, eye


def vertices(tri, rgba, index):
    tri = np.asarray(tri, np.float32)
    out = np.empty((len(tri), 3, 11), np.float32)
    out[:, :, :3] = tri
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-10)
    out[:, :, 3:6] = n[:, None, :]
    out[:, :, 6:10] = rgba
    out[:, :, 10] = index
    return out.reshape(-1, 11)


def closest(parts, objects, selected=None):
    """Najbliższa kontrolowana para siatek, a po wyborze części jej najbliższy sąsiad."""
    from host.simulation.clearance import Scene

    scene = Scene(parts, [o.box for o in objects])
    if selected not in scene.solids:
        selected = None
    pairs = [p for p in scene.pairs() if selected is None or selected in p]
    found = [scene.nearest(pairs), scene.table(None if selected is None else [selected])]
    return min(filter(None, found), key=lambda g: g.mm, default=None)


def conflicts(parts, objects, motion=None, wires=True):
    """Pary w kolizji pod nazwami ze sceny: części, płyta, przeszkody, osprzęt i niesiony klocek."""
    pairs = risks(parts, objects, getattr(motion and motion.payload, "box", None))
    pairs += [(name, f"SC{i}") for name, i in inspect_pose(parts, [o.box for o in objects], wires=wires)]
    review = getattr(motion, "review", None)
    if review:
        pairs.insert(0, review.error.conflict.pair)
    return list(dict.fromkeys((shown(a), shown(b)) for a, b in pairs))


class Renderer:
    def __init__(self):
        backend = {"backend": "egl"} if sys.platform.startswith("linux") else {}
        self.ctx = gl.create_standalone_context(require=330, **backend)
        self.closed = False
        self.targets = []
        self.owned = []  # obiekty GL na cały czas życia renderera
        try:
            self.setup()
        except BaseException:
            self.close()  # np. błąd kompilacji shadera w sterowniku
            raise

    def keep(self, item):
        self.owned.append(item)
        return item

    def setup(self):
        self.device = self.ctx.info["GL_RENDERER"]
        self.program = self.keep(self.ctx.program(vertex_shader=VERT, fragment_shader=FRAG))
        self.buffer = self.keep(self.ctx.buffer(reserve=1024, dynamic=True))
        self.vao = self.keep(
            self.ctx.vertex_array(
                self.program, [(self.buffer, "3f 3f 4f 1f", "xyz", "normal", "paint", "part")]
            )
        )
        self.ctx.enable(gl.DEPTH_TEST)
        self.fbo = None
        self.post = self.keep(self.ctx.program(vertex_shader=SCREEN, fragment_shader=POST))
        self.quad = self.keep(self.ctx.vertex_array(self.post, []))
        self.sun = self.keep(self.ctx.depth_texture((1536, 1536)))
        self.sun.compare_func = ""
        self.sun.repeat_x = self.sun.repeat_y = False
        self.sun.filter = (gl.NEAREST, gl.NEAREST)
        self.shadow_map = self.keep(self.ctx.framebuffer(depth_attachment=self.sun))
        light = Camera()
        light.ortho = True
        light.az = np.degrees(np.arctan2(0.35, -0.55))
        light.el = np.degrees(np.arctan2(1.0, np.hypot(0.35, 0.55)))
        light.span = 1250
        self.light_vp = light.matrix(1, 1)[0]
        self.program["lightVP"].write(self.light_vp.T.astype("f4").tobytes())
        self.program["sun"].value = 3
        self.ao = True
        self.ghost = False
        self.cut = (0.0, 0.0, 0.0, -1.0)
        self.heat = False
        self.gaps = False
        self.gap = None
        self.axes = False  # kierunki ruchu TCP z jakobianu
        self.mobility = None
        self.triad = False  # osie zaznaczonej części
        self.origin = None  # środek zaznaczonej części i jej osie w kolumnach
        self.slice_z = None
        self.shadow_key = None
        self.key = None
        self.names = []
        self.selected = None
        self.camera = Camera()
        self.explode = False
        self.shadows = True
        self.labels = {}
        self.warning = ""

    def close(self):
        """Zwalnia obiekty i kontekst. Kolejne wywołania nic nie robią."""
        if self.closed:
            return
        self.closed = True
        # Uchwyty GL to numery w obrębie kontekstu, więc usuwa je tylko ich własny kontekst.
        with self.ctx:
            self.drop_targets()
            while self.owned:
                self.owned.pop().release()
        self.ctx.release()

    def drop_targets(self):
        while self.targets:
            self.targets.pop().release()
        self.fbo = None

    def scene(self, q, cfg, flags, objects, motion=None):
        key = (
            tuple(q),
            cfg.tool,
            self.heat,
            self.axes,
            self.selected if self.gaps or self.triad else None,
            (self.gaps, self.triad),
            self.slice_z,
            tuple(flags.items()),
            tuple(objects),
            self.explode,
            getattr(motion, "review", None),
            (motion.job, motion.payload, motion.cloud is not None, motion.trajectory is not None)
            if motion
            else None,
        )
        if self.key == key:
            return
        parts, tip, _ = assembly(q, cfg)
        self.tip = tip
        self.gap = closest(parts, objects, self.selected) if self.gaps and not self.explode else None
        self.loads = torques(q, cfg) if self.heat else None
        self.mobility = mobility(q, cfg) if self.axes and not self.explode else None
        hits = conflicts(parts, objects, motion, flags["wires"]) if not self.explode else []
        self.warning = "  •  ".join(f"{a} / {b}" for a, b in hits[:2])
        red = {n for pair in hits for n in pair} if flags["zones"] else set()
        self.red = red
        self.origin = local_frame(self.selected, parts, objects) if self.triad and not self.explode else None
        self.floor = -1
        f = self.floor
        corners = np.array([[-900, -900, f], [900, -900, f], [900, 900, f], [-900, 900, f]])
        batch = [vertices(corners[[[0, 1, 2], [0, 2, 3]]], (0, 0, 0, 0), 0)]
        self.labels = {}
        self.names = []
        self.solids = {}

        def add(name, tri, paint):
            self.names.append(name)
            self.solids[name] = tri
            batch.append(vertices(tri, (0.99, 0.23, 0.16, 0.3) if name in red else paint, len(self.names)))

        for i, (name, tri) in enumerate(parts.items()):
            if self.explode:
                # Pull the base apart vertically and separate the tool along its axis.
                offsets = [
                    (0, 0, 0),
                    (0, 0, 48),
                    (0, 0, 107),
                    (0, -58, 150),
                    (0, 58, 150),
                    (0, 0, 230),
                    (0, -155, 214),
                    (95, 0, 245),
                    (20, 120, 255),
                    (170, 0, 232),
                    (140, 118, 260),
                    (210, 0, 200),
                    (210, 115, 208),
                    (242, 0, 165),
                    (284, 0, 120),
                    (335, 55, 214),
                    (310, -100, 155),
                    (315, 130, 130),
                    (355, -125, 66),
                    (380, 120, 53),
                ]
                shift = np.array(offsets[min(i, len(offsets) - 1)])
                tri = tri + shift
                self.labels[name] = parts.bounds[name][0] + shift
            paint = thermal(name, self.loads, cfg.tool) if self.heat else None
            add(name, tri, paint or MATERIAL[finish(name)])
        if not self.explode:
            extra = hardware(parts.frames, flags["wires"]) if flags["equipment"] else {}
            extra.update(spring_meshes(parts.frames))
            for name, (tri, bgr) in extra.items():
                add(name, tri, (*[v / 255 for v in bgr[::-1]], MATERIAL[finish(name)][3]))
            for i, obj in enumerate(objects):
                paint = (
                    tuple(v / 255 for v in obj.bgr[::-1]) + (0.2,)
                    if hasattr(obj, "bgr")
                    else (0.91, 0.55, 0.18, 0.18)
                )
                add(f"Obiekt {i + 1}", obj.mesh(), paint)
            if motion and motion.payload:
                color = (
                    tuple(v / 255 for v in motion.payload.bgr[::-1]) + (0.20,)
                    if hasattr(motion.payload, "bgr")
                    else (1.0, 0.77, 0.28, 0.12)
                )
                add("Klocek", motion.payload.mesh(), color)
        if self.selected not in self.names:
            self.selected = None
        self.count = sum(map(len, batch))
        self.points = 0
        self.line = 0
        if motion and motion.cloud is not None and not self.explode:
            pts = motion.cloud
            if self.slice_z is not None:
                pts = pts[np.abs(pts[:, 2] - self.slice_z) <= 10]
            self.points = len(pts)
            data = np.zeros((len(pts), 11), np.float32)
            data[:, :3] = pts[:, :3]
            t = np.clip(pts[:, 3] / 10, 0, 2)[:, None]
            green = np.array([0.26, 0.9, 0.71])
            yellow = np.array([1.0, 0.84, 0.32])
            red = np.array([1.0, 0.38, 0.38])
            data[:, 6:9] = green + (yellow - green) * np.minimum(t, 1) + (red - yellow) * np.maximum(0, t - 1)
            data[pts[:, 4] == 0, 6:9] = [0.43, 0.49, 0.59]
            batch.append(data)
        elif flags["cloud"] and not self.explode:
            samples = reach(cfg.kinematics, tuple(tuple(lim) for lim in cfg.joint_limits[:4]))
            if self.slice_z is not None:
                samples = samples[np.abs(samples[:, 2] - self.slice_z) <= 10]
            self.points = len(samples)
            data = np.zeros((self.points, 11), np.float32)
            data[:, :3] = samples
            z = np.clip(samples[:, 2] / 500, 0, 1)
            data[:, 6:9] = np.stack((0.15 + 0.8 * z, 0.86 - 0.45 * z, 0.95 - 0.72 * z), axis=1)
            batch.append(data)
        if motion and len(motion.path) and not self.explode:
            self.line = len(motion.path)
            data = np.zeros((self.line, 11), np.float32)
            data[:, :3] = motion.path
            data[:, 6:9] = [1, 0.76, 0.13]
            batch.append(data)
        self.gauge = 0
        if self.gap and self.gap.points:
            self.gauge = 2
            data = np.zeros((2, 11), np.float32)
            data[:, :3] = self.gap.points
            data[:, 6:9] = [1.0, 0.25, 0.85]
            batch.append(data)
        if self.mobility:
            # Długość odcinka to ruch TCP na 1° osi, powiększony 30 razy.
            self.gauge += 6
            data = np.zeros((6, 11), np.float32)
            for i, (way, gain) in enumerate(zip(self.mobility.directions, self.mobility.gains)):
                reach_mm = 30 * max(gain, 0.2) * way
                data[2 * i : 2 * i + 2, :3] = tip - reach_mm, tip + reach_mm
                data[2 * i : 2 * i + 2, 6:9] = LEVELS[self.mobility.state] if i == 2 else [0.35, 0.65, 0.95]
            batch.append(data)
        if self.origin:
            center, axes = self.origin
            self.gauge += 6
            data = np.zeros((6, 11), np.float32)
            for i, color in enumerate(AXES):
                data[2 * i : 2 * i + 2, :3] = center, center + TRIAD_MM * axes[:, i]
                data[2 * i : 2 * i + 2, 6:9] = color
            batch.append(data)
        data = np.concatenate(batch)
        if self.buffer.size < data.nbytes:
            self.buffer.orphan(data.nbytes)
        self.buffer.write(data)
        self.key = key

    def resize(self, w, h):
        self.drop_targets()
        size = (w, h)

        def keep(item):
            self.targets.append(item)
            return item

        self.depth = keep(self.ctx.depth_texture(size))
        self.depth.compare_func = ""
        self.rgb = keep(self.ctx.texture(size, 4))
        self.back = keep(self.ctx.texture(size, 4))
        self.other = keep(self.ctx.framebuffer([self.back], self.depth))
        # simple_framebuffer nie zwalnia swoich buforów, więc tworzymy je jawnie.
        color = keep(self.ctx.renderbuffer(size, components=4))
        depth = keep(self.ctx.depth_renderbuffer(size))
        self.output = keep(self.ctx.framebuffer(color, depth))
        self.fbo = keep(self.ctx.framebuffer([self.rgb], self.depth))

    def draw(self, w, h):
        if not self.fbo or self.fbo.size != (w, h):
            self.resize(w, h)
        self.vp, eye = self.camera.matrix(w, h)
        p = self.program
        p["eye"].value = tuple(eye)
        p["cut"].value = self.cut
        p["back"].value = tuple(self.camera.basis()[2])
        p["ortho"].value = self.camera.ortho
        selected = self.names.index(self.selected) + 1 if self.selected in self.names else -1
        ghost = selected if self.ghost else -1
        p["selected"].value = selected
        p["shadows"].value = self.shadows
        self.ctx.enable(gl.DEPTH_TEST)
        stamp = (self.key, self.cut, ghost)
        if self.shadows and self.shadow_key != stamp:
            self.shadow_map.use()
            self.shadow_map.clear(depth=1.0)
            self.back.use(3)
            p["vp"].write(self.light_vp.T.astype("f4").tobytes())
            p["mode"].value = 1
            p["hidden"].value = ghost
            self.vao.render(first=6, vertices=self.count - 6)
            self.shadow_key = stamp
        self.sun.use(3)
        p["vp"].write(self.vp.T.astype("f4").tobytes())
        for target in [self.other, self.fbo] if ghost > 0 else [self.fbo]:
            target.use()
            target.clear(0.05, 0.08, 0.12, 0.0)
            p["hidden"].value = ghost if target is self.other else -1
            if eye[2] > self.floor and not self.explode:
                p["mode"].value = 2
                self.vao.render(vertices=6)
            p["mode"].value = 0
            self.vao.render(first=6, vertices=self.count - 6)
        if self.points:
            p["mode"].value = 3
            self.ctx.point_size = 3
            self.vao.render(gl.POINTS, first=self.count, vertices=self.points)
        if self.line:
            p["mode"].value = 3
            self.vao.render(gl.LINE_STRIP, first=self.count + self.points, vertices=self.line)
            self.ctx.point_size = 3
            self.vao.render(gl.POINTS, first=self.count + self.points, vertices=self.line)
        if self.gauge:
            # Linia pomiarowa ma być widoczna także za częściami.
            first = self.count + self.points + self.line
            self.ctx.disable(gl.DEPTH_TEST)
            self.fbo.color_mask = True, True, True, False  # kanał alfa z numerem części zostaje do wskazywania
            self.fbo.use()  # maska działa dopiero po ponownym wybraniu bufora
            p["mode"].value = 3
            self.vao.render(gl.LINES, first=first, vertices=self.gauge)
            self.ctx.point_size = 7
            self.vao.render(gl.POINTS, first=first, vertices=self.gauge)
            self.fbo.color_mask = True, True, True, True
            self.ctx.enable(gl.DEPTH_TEST)
        self.output.use()
        self.ctx.disable(gl.DEPTH_TEST)
        for unit, (name, tex) in enumerate(
            [("imageTex", self.rgb), ("zTex", self.depth), ("behind", self.back)]
        ):
            tex.use(unit)
            self.post[name].value = unit
        self.post["ao"].value = self.ao
        self.post["ortho"].value = self.camera.ortho
        self.post["ghost"].value = ghost
        self.quad.render(vertices=3)
        self.raw = self.output.read(components=4)
        return self.raw

    def at(self, x, y):
        """Część w pikselu obrazu, bez zmiany zaznaczenia."""
        w, h = self.fbo.size
        idx = self.raw[((h - 1 - y) * w + x) * 4 + 3] if 0 <= x < w and 0 <= y < h else 0
        return self.names[idx - 1] if 0 < idx <= len(self.names) else None

    def pick(self, x, y):
        self.selected = self.at(x, y)
        return self.selected

    def surface(self, x, y):
        w, h = self.fbo.size
        if not (0 <= x < w and 0 <= y < h and self.raw[((h - 1 - y) * w + x) * 4 + 3]):
            return None
        raw = self.fbo.read(viewport=(x, h - 1 - y, 1, 1), attachment=-1, components=1, dtype="f4")
        if any(self.cut[:3]):
            # Na przecięciu bufor głębi zna tylko tylną ścianę. Właściwy punkt leży na płaszczyźnie cięcia.
            origin, way = ray(self.vp, x + 0.5, y + 0.5, w, h)
            name = self.at(x, y)
            found = cast({name: self.solids[name]}, origin, way, self.cut)
            slope = float(np.dot(self.cut[:3], way))
            if found and found.inside and abs(slope) > 1e-6:
                return origin - (np.dot(self.cut[:3], origin) + self.cut[3]) / slope * way
        depth = float(np.frombuffer(raw, np.float32)[0])
        v = np.linalg.solve(self.vp, [2 * (x + 0.5) / w - 1, 1 - 2 * (y + 0.5) / h, 2 * depth - 1, 1])
        return v[:3] / v[3]
