/* The view from behind the robot while it drives: its own map, with walls and furniture standing up. Drawn from the map, so it moves at once and needs no photo.
   The map does not say how high things are, so every wall and every piece of furniture has one height. What stands between you and the robot is left out. */
// how far away the eye is, how steep it looks down (degrees), and how far it looks past the robot
const VIEWS = { behind: [1.63, 40, 0.55], above: [3.4, 84, 0.3], eye: [0, 7, 1] }, D = Math.PI / 180;
const WALL = 0.5, LOW = 0.24, BODY = 0.17, INK = [0.063, 0.133, 0.169];
const VERTEX = `attribute vec3 p,c;uniform vec3 e,s,u,f;uniform vec4 r,b;uniform vec2 z;uniform float own;varying vec3 w,k;varying float d;
  void main(){w=own>.5?vec3(r.xy+vec2(p.x*r.z-p.y*r.w,p.x*r.w+p.y*r.z),p.z):p;k=c;vec3 q=w-e;d=dot(q,f);gl_Position=vec4(dot(q,s)*z.x,dot(q,u)*z.y,(d*20.1-4.)/19.9,d);}`;
const FRAGMENT = `precision highp float;uniform vec4 r,b;uniform float own,cut;uniform sampler2D t;varying vec3 w,k;varying float d;
  void main(){vec3 c=k;vec2 v=w.xy-r.xy;float l=length(v),a=dot(v,r.zw)/max(l,.001);
    if(own<.5){if(k.r<0.){c=texture2D(t,(w.xy-b.xy)/b.zw).rgb;c+=vec3(1.,.71,.28)*.34*smoothstep(.42,.56,a)*(1.-smoothstep(.2,1.9,l));}
      else{if(d<cut||l<.22)discard;c=mix(c,vec3(1.,.36,.27),.85*smoothstep(.62,.3,l)*smoothstep(.3,.7,a));}}
    gl_FragColor=vec4(mix(c,vec3(${INK}),smoothstep(5.,10.,d)),1.);}`;
const minus = (a, b) => a.map((v, i) => v - b[i]), cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], unit = a => { const n = Math.hypot(...a); return a.map(v => v / n); };
const quad = (out, a, b, c, d, col) => { for (const p of [a, b, c, a, c, d]) out.push(...p, ...col); };

/* how high each cell stands: 0, furniture, or a wall when it lies on the outline of a room */
const known = { rooms: '', high: new Map() }; // the map grows every second while it drives: work out only the new cells
function heights(m, rooms) {
  const shape = JSON.stringify(rooms); if (shape !== known.rooms) { known.rooms = shape; known.high.clear(); }
  const h = new Float32Array(m.w * m.h), edges = rooms.flatMap(r => r.b.map((p, i) => [p, r.b[(i + 1) % r.b.length]]));
  for (let y = 0; y < m.h; y++) for (let x = 0; x < m.w; x++) if (m.full(x, y)) {
    const px = m.x + (x + 0.5) * m.cell, py = m.y + (y + 0.5) * m.cell;
    const key = `${Math.round(px / m.cell * 2)},${Math.round(py / m.cell * 2)}`; let high = known.high.get(key);
    if (high === undefined) known.high.set(key, high = edges.some(([a, b]) => { const dx = b[0] - a[0], dy = b[1] - a[1], k = Math.max(0, Math.min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / (dx * dx + dy * dy || 1))); return Math.hypot(a[0] + dx * k - px, a[1] + dy * k - py) < 0.11; }) ? WALL : LOW); h[y * m.w + x] = high;
  }
  return h;
}
/* neighbours that look the same become one face */
export function solid(m, rooms) {
  const h = heights(m, rooms), at = (x, y) => x < 0 || y < 0 || x >= m.w || y >= m.h ? 0 : h[y * m.w + x], X = i => m.x + i * m.cell, Y = i => m.y + i * m.cell, out = [];
  const runs = (n, key, put) => { for (let i = 0; i < n;) { const k = key(i); let j = i + 1; while (j < n && key(j) === k) j++; if (k) put(i, j, k); i = j; } };
  const tone = (z, top, side) => z === WALL ? top : side;
  for (let y = 0; y < m.h; y++) runs(m.w, x => at(x, y), (a, b, z) => quad(out, [X(a), Y(y), z], [X(b), Y(y), z], [X(b), Y(y + 1), z], [X(a), Y(y + 1), z], tone(z, [0.8, 0.89, 0.89], [0.55, 0.73, 0.78])));
  for (let y = 0; y <= m.h; y++) for (const s of [0, -1]) runs(m.w, x => at(x, y + s) > at(x, y - 1 - s) ? at(x, y + s) : 0, (a, b, z) => quad(out, [X(a), Y(y), 0], [X(b), Y(y), 0], [X(b), Y(y), z], [X(a), Y(y), z], tone(z, [0.36, 0.52, 0.57], [0.29, 0.44, 0.5])));
  for (let x = 0; x <= m.w; x++) for (const s of [0, -1]) runs(m.h, y => at(x + s, y) > at(x - 1 - s, y) ? at(x + s, y) : 0, (a, b, z) => quad(out, [X(x), Y(a), 0], [X(x), Y(b), 0], [X(x), Y(b), z], [X(x), Y(a), z], tone(z, [0.45, 0.62, 0.67], [0.37, 0.54, 0.6])));
  return out;
}
function body() {
  const out = [], top = [1, 0.71, 0.28], dark = [0.063, 0.133, 0.169], n = 72, z = 0.14, at = i => [Math.cos(i / n * 2 * Math.PI) * BODY, Math.sin(i / n * 2 * Math.PI) * BODY];
  for (let i = 0; i < n; i++) { const [a, b] = [at(i), at(i + 1)], light = 0.5 + 0.2 * Math.cos(i / n * 2 * Math.PI + 2); out.push(0, 0, z, ...top, ...a, z, ...top, ...b, z, ...top); quad(out, [...a, 0.01], [...b, 0.01], [...b, z], [...a, z], top.map(v => v * light)); }
  for (const p of [[0.12, 0], [-0.06, 0.085], [-0.02, 0], [0.12, 0], [-0.02, 0], [-0.06, -0.085]]) out.push(...p, z + 0.004, ...dark);
  return out;
}

export function chase(canvas) {
  const gl = canvas.getContext('webgl', { antialias: true, alpha: false }); if (!gl) return null;
  let on = false, due = 0, last = 0, to = null, now = null, plan = null, cells = null, box = null, prog, at, tex, parts = {}, drawn = '', built, view = 'behind', far = 1, side = 0, tip = 0;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches, ask = () => { if (on && !due) due = requestAnimationFrame(draw); };

  function start() {
    prog = gl.createProgram(); parts = {}; tex = gl.createTexture(); drawn = ''; built = undefined;
    for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) { const o = gl.createShader(type); gl.shaderSource(o, source); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(o)); gl.attachShader(prog, o); }
    gl.bindAttribLocation(prog, 0, 'p'); gl.bindAttribLocation(prog, 1, 'c'); gl.linkProgram(prog); gl.useProgram(prog); at = Object.fromEntries(['e', 's', 'u', 'f', 'r', 'b', 'z', 'own', 'cut'].map(n => [n, gl.getUniformLocation(prog, n)]));
    gl.enableVertexAttribArray(0); gl.enableVertexAttribArray(1); gl.enable(gl.DEPTH_TEST); fill('body', body());
  }
  function fill(name, list) { const o = parts[name] ||= { buffer: gl.createBuffer() }; o.n = list.length / 6; gl.bindBuffer(gl.ARRAY_BUFFER, o.buffer); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(list), gl.STATIC_DRAW); }
  function part(name) { const o = parts[name]; if (!o?.n) return; gl.bindBuffer(gl.ARRAY_BUFFER, o.buffer); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 24, 0); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 24, 12); gl.drawArrays(gl.TRIANGLES, 0, o.n); }

  /* the floor is a drawing: rooms, a line every half metre to feel the speed, no-go zones and your spots */
  function floor() {
    const all = plan.rooms.flatMap(r => r.b), xs = all.map(p => p[0]), ys = all.map(p => p[1]), x = Math.min(...xs) - 1, y = Math.min(...ys) - 1, w = Math.max(...xs) + 1 - x, h = Math.max(...ys) + 1 - y, N = Math.min(2048, gl.getParameter(gl.MAX_TEXTURE_SIZE)); box = [x, y, w, h];
    const c = Object.assign(document.createElement('canvas'), { width: N, height: N }), g = c.getContext('2d'); g.fillStyle = '#10222b'; g.fillRect(0, 0, N, N); g.scale(N / w, N / h); g.translate(-x, -y);
    const path = b => { g.beginPath(); b.forEach(p => g.lineTo(p[0], p[1])); g.closePath(); };
    g.save(); g.beginPath(); for (const r of plan.rooms) { r.b.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.closePath(); } g.clip('nonzero'); g.fillStyle = '#1e3d4a'; g.fillRect(x, y, w, h);
    g.strokeStyle = 'rgba(160,205,215,.2)'; g.lineWidth = 0.014; g.beginPath(); for (let i = Math.ceil(x * 2) / 2; i < x + w; i += 0.5) { g.moveTo(i, y); g.lineTo(i, y + h); } for (let i = Math.ceil(y * 2) / 2; i < y + h; i += 0.5) { g.moveTo(x, i); g.lineTo(x + w, i); } g.stroke(); g.restore();
    g.strokeStyle = '#7eb0bc'; g.lineWidth = 0.03; for (const r of plan.rooms) { path(r.b); g.stroke(); }
    for (const z of plan.zones) { path(z.b); g.fillStyle = 'rgba(255,110,90,.4)'; g.fill(); g.strokeStyle = '#ff9a86'; g.lineWidth = 0.04; g.stroke(); }
    for (const s of plan.spots.filter(p => p.use)) { g.beginPath(); g.arc(s.x, s.y, 0.09, 0, 7); g.fillStyle = s.use === 'pet' ? '#ff8f76' : '#e6f0ee'; g.fill(); }
    gl.bindTexture(gl.TEXTURE_2D, tex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, c); gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
    const f = [], sky = [-1, 0, 0]; quad(f, [x, y, 0], [x + w, y, 0], [x + w, y + h, 0], [x, y + h, 0], sky); fill('floor', f);
  }

  function draw(t) {
    due = 0; if (!on || !to || !plan?.rooms.length || gl.isContextLost()) return; 
    const sig = JSON.stringify(plan); if (sig !== drawn) { drawn = sig; built = undefined; floor(); } if (cells !== built) { built = cells; fill('things', cells ? solid(cells, plan.rooms) : []); }
    const k = still || !now ? 1 : 1 - Math.exp(-Math.min(60, t - last) / 170); last = t; now ||= [...to]; const turn = Math.atan2(Math.sin(to[2] - now[2]), Math.cos(to[2] - now[2])); now = [now[0] + (to[0] - now[0]) * k, now[1] + (to[1] - now[1]) * k, now[2] + turn * k];
    const q = Math.min(2, devicePixelRatio || 1), W = Math.round(canvas.clientWidth * q), H = Math.round(canvas.clientHeight * q); if (!W || !H) return; if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
    const [x, y, a] = now, c = Math.cos(a), s = Math.sin(a), eye = view === 'eye', [away, steep, past] = VIEWS[view], R = away * far, P = Math.max(eye ? -30 : 12, Math.min(88, steep + tip)) * D, C = Math.cos(a + side), S = Math.sin(a + side);
    const e = eye ? [x + c * 0.1, y + s * 0.1, 0.3] : [x - C * R * Math.cos(P), y - S * R * Math.cos(P), R * Math.sin(P)], f = eye ? [C * Math.cos(P), S * Math.cos(P), -Math.sin(P)] : unit(minus([x + C * past * far, y + S * past * far, 0], e)), r = unit(cross(f, [0, 0, 1])), u = cross(r, f), v = 1 / Math.tan(Math.max(0.5, Math.atan(0.62 * H / W)));
    gl.viewport(0, 0, W, H); gl.clearColor(...INK, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniform3fv(at.e, e); gl.uniform3fv(at.s, r); gl.uniform3fv(at.u, u); gl.uniform3fv(at.f, f); gl.uniform4f(at.r, x, y, c, s); gl.uniform4fv(at.b, box); gl.uniform2f(at.z, v * H / W, v); gl.uniform1f(at.cut, eye ? -9 : minus([x, y, 0], e).reduce((n, p, i) => n + p * f[i], 0) - 0.2);
    gl.uniform1f(at.own, 0); part('floor'); part('things'); if (!eye) { gl.uniform1f(at.own, 1); part('body'); }
    if (Math.hypot(to[0] - now[0], to[1] - now[1]) + Math.abs(turn) > 0.002) ask();
  }

  /* one finger turns around the robot, two fingers or the wheel zoom, a double tap goes back */
  const fingers = new Map(), pinch = () => { const [a, b = a] = [...fingers.values()]; return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, Math.hypot(a[0] - b[0], a[1] - b[1])]; }, zoom = k => { far = Math.max(0.55, Math.min(3, far * k)); ask(); }, back = () => { far = 1; side = tip = 0; ask(); };
  canvas.addEventListener('pointerdown', e => { fingers.set(e.pointerId, [e.clientX, e.clientY]); canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', e => {
    if (!fingers.has(e.pointerId)) return; const a = pinch(); fingers.set(e.pointerId, [e.clientX, e.clientY]); const b = pinch(), way = view === 'eye' ? 1 : -1;
    if (a[2] > 20 && b[2] > 20) zoom(a[2] / b[2]); side -= way * (a[0] - b[0]) * -0.007; tip = Math.max(-80, Math.min(80, tip + (b[1] - a[1]) * -way * 0.35)); ask();
  });
  ['pointerup', 'pointercancel'].forEach(n => canvas.addEventListener(n, e => fingers.delete(e.pointerId))); canvas.addEventListener('dblclick', back);
  canvas.addEventListener('wheel', e => { e.preventDefault(); zoom(Math.exp(e.deltaY * 0.0015)); }, { passive: false });

  start(); canvas.addEventListener('webglcontextlost', e => e.preventDefault()); canvas.addEventListener('webglcontextrestored', () => { start(); ask(); });
  new ResizeObserver(ask).observe(canvas);
  return {
    map(p, m) { plan = p; cells = m; ask(); },
    robot(p) { to = p && p[2] != null ? [p[0], p[1], p[2] * Math.PI / 180] : null; ask(); },
    look(v) { view = v; back(); },
    show(v) { on = v; now = null; ask(); },
  };
}
