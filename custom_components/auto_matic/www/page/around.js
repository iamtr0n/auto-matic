/* The view all around: the photos of one turn, each put back where the camera looked, on the graphics chip. Drag to look, pinch or scroll to zoom.
   The lens numbers were fitted from a robot's own photos. Where no photo looked it stays striped: nothing is made up. */
const D = Math.PI / 180, LENS = { w: 1360, h: 1120, f: 598, k: -0.017, cx: 698, cy: 563, ahead: 0.057, left: 0.07, turn: -8.5 }, FAR = 2.5;
const near = a => ((a % 360) + 540) % 360 - 180;
const num = v => { const s = String(+v.toPrecision(6)); return /[.e]/.test(s) ? s : s + '.'; };

/* rows: picture right, picture down, where it looks */
function rows(yaw) { const c = Math.cos(yaw), s = Math.sin(yaw); return [[s, -c, 0], [0, 0, -1], [c, s, 0]]; }

function pixel(az, el) {
  const x = -Math.sin(az) * Math.cos(el), y = -Math.sin(el), t = Math.acos(Math.max(-1, Math.min(1, Math.cos(az) * Math.cos(el)))), r = LENS.f * t * (1 + LENS.k * t * t), q = Math.hypot(x, y) || 1;
  return [LENS.cx + r * x / q, LENS.cy + r * y / q, t];
}

/* every photo has its own exposure: even them out where two of them see the same thing */
function gains(shots) {
  const W = 136, H = 112, g = Object.assign(document.createElement('canvas'), { width: W, height: H }).getContext('2d', { willReadFrequently: true });
  const px = shots.map(s => { g.drawImage(s.img, 0, 0, W, H); return g.getImageData(0, 0, W, H).data; }), pairs = [];
  const light = (i, az, el) => {
    const p = pixel(az, el), x = p[0] / 10 | 0, y = p[1] / 10 | 0; if (p[2] > 1.05 || x < 0 || y < 0 || x >= W || y >= H) return null;
    const o = (y * W + x) * 4, v = (px[i][o] + 2 * px[i][o + 1] + px[i][o + 2]) / 4; return v > 12 && v < 235 ? Math.log(v) : null;
  };
  for (let i = 0; i < shots.length; i++) for (let j = i + 1; j < shots.length; j++) {
    let sum = 0, n = 0;
    for (let a = 0; a < 360; a += 4) for (let e = -5; e <= 35; e += 4) {
      const u = light(i, near(a - shots[i].h) * D, e * D), v = u === null ? null : light(j, near(a - shots[j].h) * D, e * D); if (v !== null) { sum += v - u; n++; }
    }
    if (n > 40) pairs.push([i, j, sum / n, n]);
  }
  const out = shots.map(() => 0);
  for (let round = 0; round < 60; round++) for (let i = 0; i < out.length; i++) {
    let top = 0, all = 0.001; for (const [a, b, d, n] of pairs) { if (a === i) { top += n * (out[b] + d); all += n; } if (b === i) { top += n * (out[a] - d); all += n; } }
    out[i] = top / all * 0.98;
  }
  return out.map(v => Math.exp(Math.max(-0.9, Math.min(0.9, v))));
}

/* m: the rows of each photo, with its place in w */
function shader(n) {
  let s = `precision highp float;varying vec2 q;uniform vec2 z,v;uniform vec4 m[${n * 3}];uniform float g[${n}];`;
  for (let i = 0; i < n; i++) s += `uniform sampler2D t${i};`;
  s += `vec3 see(vec3 r){float t=acos(clamp(r.z,-1.,1.)),l=max(length(r.xy),1e-5);vec2 u=vec2(${LENS.cx}.,${LENS.cy}.)+${LENS.f}.*t*(1.+(${LENS.k})*t*t)*r.xy/l;
    return vec3(u/vec2(${LENS.w}.,${LENS.h}.),pow(clamp(1.-t/1.16,0.,1.),14.)*1e3*smoothstep(0.,40.,900.-max(0.,u.x-780.)*.17-u.y)*step(8.,u.x)*step(u.x,1352.)*step(8.,u.y));}
    void main(){vec3 r=normalize(vec3(1.,-q.x*z.x,q.y*z.y));float a=cos(v.y),b=sin(v.y);r=vec3(r.x*a-r.z*b,r.y,r.x*b+r.z*a);a=cos(v.x);b=sin(v.x);r=vec3(r.x*a-r.y*b,r.x*b+r.y*a,r.z);
    vec3 p=r*${num(FAR)};vec4 o=vec4(0.);vec3 k,d;`;
  for (let i = 0; i < n; i++) { const [a, b, c] = [i * 3, i * 3 + 1, i * 3 + 2]; s += `d=normalize(p-vec3(m[${a}].w,m[${b}].w,m[${c}].w));k=see(vec3(dot(d,m[${a}].xyz),dot(d,m[${b}].xyz),dot(d,m[${c}].xyz)));if(k.z>0.)o+=vec4(texture2D(t${i},k.xy).rgb*g[${i}],1.)*k.z;`; }
  return s + 'float h=step(mod(gl_FragCoord.x+gl_FragCoord.y,18.),1.5)*.09;gl_FragColor=vec4(o.a>1e-9?o.rgb/o.a:vec3(.06+h),1.);}';
}

export function around(canvas) {
  const gl = canvas.getContext('webgl', { antialias: false, alpha: false }); if (!gl) return null;
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let prog = null, tex = [], yaw = 0, pitch = 4 * D, fov = 75, due = 0, home = 0, spin = [0, 0], last = 0, tapped = 0, moved = 0; const fingers = new Map();

  const ask = () => { if (!due) due = requestAnimationFrame(draw); };
  const look = (y, p, f) => { yaw = y; pitch = Math.max(-60 * D, Math.min(88 * D, p)); fov = Math.max(20, Math.min(110, f)); ask(); };
  function draw(t) {
    due = 0; if (!prog) return; const dt = Math.min(50, t - last); last = t;
    if (!fingers.size && Math.abs(spin[0]) + Math.abs(spin[1]) > 1e-5) { const k = Math.exp(-dt / 260); look(yaw + spin[0] * dt, pitch + spin[1] * dt, fov); spin = spin.map(v => v * k); }
    const r = Math.min(2, devicePixelRatio || 1), w = Math.round(canvas.clientWidth * r), h = Math.round(canvas.clientHeight * r); if (!w || !h) return;
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    const f = Math.tan(fov * D / 2); gl.viewport(0, 0, w, h); gl.uniform2f(gl.getUniformLocation(prog, 'z'), f * w / h, f); gl.uniform2f(gl.getUniformLocation(prog, 'v'), yaw, pitch); gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function part(type, source) { const o = gl.createShader(type); gl.shaderSource(o, source); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(o) || 'shader'); gl.attachShader(prog, o); }
  function clear() { tex.forEach(t => gl.deleteTexture(t)); tex = []; if (prog) gl.deleteProgram(prog); prog = null; spin = [0, 0]; }

  /* shots: {img, h: degrees, x, y: metres} */
  function show(shots, turn) {
    clear(); prog = gl.createProgram(); part(gl.VERTEX_SHADER, 'attribute vec2 p;varying vec2 q;void main(){q=p;gl_Position=vec4(p,0.,1.);}'); part(gl.FRAGMENT_SHADER, shader(shots.length));
    gl.bindAttribLocation(prog, 0, 'p'); gl.linkProgram(prog); if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog) || 'link'); gl.useProgram(prog);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const mx = shots.reduce((s, p) => s + p.x, 0) / shots.length, my = shots.reduce((s, p) => s + p.y, 0) / shots.length, m = [];
    shots.forEach((s, i) => {
      tex.push(gl.createTexture()); gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, tex[i]); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, s.img); gl.uniform1i(gl.getUniformLocation(prog, 't' + i), i);
      for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      const a = Math.cos(s.h * D), b = Math.sin(s.h * D), at = [s.x - mx + LENS.ahead * a - LENS.left * b, s.y - my + LENS.ahead * b + LENS.left * a, 0];
      rows((s.h + LENS.turn) * D).forEach((r, k) => m.push(...r, at[k]));
    });
    gl.uniform4fv(gl.getUniformLocation(prog, 'm'), new Float32Array(m)); gl.uniform1fv(gl.getUniformLocation(prog, 'g'), new Float32Array(gains(shots)));
    if (turn) { home = shots[0].h * D; look(home, 4 * D, canvas.clientHeight > canvas.clientWidth ? 100 : 70); } else ask();
  }

  /* one finger turns, two zoom; it glides on when let go; a double tap goes back */
  const at = () => { const [a, b = a] = [...fingers.values()]; return { x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, d: Math.hypot(a[0] - b[0], a[1] - b[1]) }; };
  canvas.addEventListener('pointerdown', e => { fingers.set(e.pointerId, [e.clientX, e.clientY, e.timeStamp]); spin = [0, 0]; moved = fingers.size > 1 ? 99 : 0; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', e => {
    const o = fingers.get(e.pointerId); if (!o) return; const a = at(), dt = Math.max(1, e.timeStamp - o[2]); fingers.set(e.pointerId, [e.clientX, e.clientY, e.timeStamp]);
    const b = at(), k = fov * D / canvas.clientHeight, two = a.d > 20 && b.d > 20, x = (b.x - a.x) * k, y = (b.y - a.y) * k; moved += Math.abs(b.x - a.x) + Math.abs(b.y - a.y);
    spin = two || still ? [0, 0] : [spin[0] * 0.6 + x / dt * 0.4, spin[1] * 0.6 + y / dt * 0.4]; look(yaw + x, pitch + y, two ? fov * a.d / b.d : fov);
  });
  const up = e => {
    const o = fingers.get(e.pointerId); if (!o) return; fingers.delete(e.pointerId); if (e.timeStamp - o[2] > 80) spin = [0, 0];
    if (e.type === 'pointerup' && moved < 8 && !fingers.size) { if (e.timeStamp - tapped < 320) { tapped = 0; spin = [0, 0]; look(home, 4 * D, 70); } else tapped = e.timeStamp; }
    last = performance.now(); ask();
  };
  ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(n => canvas.addEventListener(n, up));
  canvas.addEventListener('wheel', e => { e.preventDefault(); look(yaw, pitch, fov * Math.exp(e.deltaY * 0.002)); }, { passive: false });
  canvas.addEventListener('keydown', e => {
    const k = { ArrowLeft: [0.2, 0, 1], ArrowRight: [-0.2, 0, 1], ArrowUp: [0, 0.1, 1], ArrowDown: [0, -0.1, 1], '+': [0, 0, 0.85], '=': [0, 0, 0.85], '-': [0, 0, 1.18] }[e.key];
    if (k) { e.preventDefault(); e.stopPropagation(); look(yaw + k[0], pitch + k[1], fov * k[2]); }
  });
  const sized = new ResizeObserver(ask); sized.observe(canvas);
  return { show, clear, free() { clear(); sized.disconnect(); } };
}
