/* A joystick that sends speeds only while it is held. The server stops the robot when they stop coming, so a lost phone is safe. Arrow keys work too. */
export function stick(pad, send, slow) {
  const knob = pad.firstElementChild, REST = 180, DEAD = 0.15, keys = new Set(); let finger = null, speed = [0, 0], beat = 0, busy = false;
  const go = (f, t) => { if (busy && (f || t)) return; busy = true; send(f, t).finally(() => { busy = false; }); }; // never queue speeds on a slow line; a stop always goes
  const aim = (x, y) => { const n = Math.max(1, Math.hypot(x, y)); x /= n; y /= n; knob.style.transform = `translate(${x * 62}%,${y * 62}%)`; speed = [-y, -x].map(v => Math.abs(v) < DEAD ? 0 : +(v * (slow() ? 0.5 : 1)).toFixed(2)); };
  const tick = () => { go(...speed); beat = setTimeout(tick, REST); };
  const start = () => { pad.classList.add('on'); clearTimeout(beat); tick(); };
  const stop = () => { if (!pad.classList.contains('on')) return; finger = null; keys.clear(); clearTimeout(beat); knob.style.transform = ''; pad.classList.remove('on'); go(0, 0); };
  const from = e => { const r = pad.getBoundingClientRect(); aim(((e.clientX - r.left) / r.width * 2 - 1) / 0.7, ((e.clientY - r.top) / r.height * 2 - 1) / 0.7); };
  pad.addEventListener('pointerdown', e => { if (finger !== null || pad.getAttribute('aria-disabled') === 'true') return; e.preventDefault(); pad.focus({ preventScroll: true }); finger = e.pointerId; pad.setPointerCapture(finger); from(e); start(); });
  pad.addEventListener('pointermove', e => { if (e.pointerId === finger) from(e); });
  ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(n => pad.addEventListener(n, e => { if (e.pointerId === finger) stop(); }));
  const typed = () => { const has = k => keys.has(k) ? 1 : 0; aim((has('ArrowRight') - has('ArrowLeft')) * 0.6, (has('ArrowDown') - has('ArrowUp')) * 0.8); };
  pad.addEventListener('keydown', e => { if (!e.key.startsWith('Arrow') || pad.getAttribute('aria-disabled') === 'true') return; e.preventDefault(); if (e.repeat) return; const first = !keys.size; keys.add(e.key); typed(); if (first) start(); });
  pad.addEventListener('keyup', e => { if (!keys.delete(e.key)) return; if (keys.size) typed(); else stop(); });
  pad.addEventListener('blur', stop); const hidden = () => { if (document.hidden) stop(); }; document.addEventListener('visibilitychange', hidden); window.addEventListener('blur', stop);
  return () => { stop(); document.removeEventListener('visibilitychange', hidden); window.removeEventListener('blur', stop); };
}
