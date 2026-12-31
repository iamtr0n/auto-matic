#!/usr/bin/env node
/* Uses the AutoMatic page of the demo home the way a person would, checks it and takes its pictures. Usage: node demo/page.js http://127.0.0.1:8199 OUT_DIR */
const pw = require('playwright-core'), path = require('path'), assert = require('assert');
const [, , BASE, OUT] = process.argv, wait = ms => new Promise(r => setTimeout(r, ms));
let broken;
(async () => {
  let token; const id = BASE + '/';
  const api = async (method, url, body, form) => {
    const r = await fetch(BASE + url, { method, headers: { ...(form ? {} : { 'Content-Type': 'application/json' }), ...(token ? { Authorization: 'Bearer ' + token } : {}) }, body: form ? new URLSearchParams(form) : body && JSON.stringify(body) });
    if (!r.ok) throw new Error(`${method} ${url} ${r.status} ${await r.text()}`); return r.json();
  };
  const { auth_code } = await api('POST', '/api/onboarding/users', { client_id: id, name: 'Demo', username: 'demo', password: 'demo-only', language: 'en' });
  const tokens = await api('POST', '/auth/token', null, { grant_type: 'authorization_code', code: auth_code, client_id: id }); token = tokens.access_token;
  await api('POST', '/api/onboarding/core_config', {}); await api('POST', '/api/onboarding/analytics', {}); await api('POST', '/api/onboarding/integration', { client_id: id, redirect_uri: id });
  await api('POST', '/api/config/config_entries/flow', { handler: 'matic_robot' }); await wait(500); let flow = await api('POST', '/api/config/config_entries/flow', { handler: 'auto_matic' });
  for (const page of [{ robot: 'vacuum.demo_robot', photos: true, rooms: ['Living room', 'Office'] }, { alarm_mode: 'none' }, { checks_tell: 'odd' }, { ai_task: 'ai_task.demo_eyes' }]) flow = await api('POST', '/api/config/config_entries/flow/' + flow.flow_id, page);
  assert.equal(flow.type, 'create_entry');

  const b = await pw.chromium.launch({ executablePath: process.env.CHROMIUM || undefined, args: ['--use-angle=metal', '--enable-gpu'] }), problems = [];
  const open = async (dark, w, h, touch = false) => {
    const c = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, colorScheme: dark ? 'dark' : 'light', hasTouch: touch }), p = await c.newPage();
    p.on('pageerror', e => /auto_matic/.test(e.stack || '') && problems.push(e.message)); p.on('console', m => m.type() === 'error' && /auto_matic/.test(m.location().url) && problems.push(m.text()));
    await p.addInitScript(t => localStorage.setItem('hassTokens', t), JSON.stringify({ ...tokens, hassUrl: BASE, clientId: id, expires: Date.now() + 1.7e6 })); await p.goto(BASE + '/auto-matic'); await p.locator('auto-matic-page .rooms polygon').first().waitFor({ state: 'attached', timeout: 25000 }); await wait(4500); const keep = p.getByText('Confirm', { exact: true }).last(); if (await keep.isVisible()) { await keep.click(); await wait(600); } return p;
  };
  const inPage = (p, fn, arg) => p.locator('auto-matic-page').evaluate(fn, arg), shot = (p, n, full = false) => p.screenshot({ path: path.join(OUT, n + '.png'), fullPage: full });
  const click = (p, n) => p.locator('auto-matic-page').getByRole('button', { name: n, exact: true }).click();
  const state = p => inPage(p, e => e.now), until = async (p, what, ok, s = 40) => { for (let i = 0; i < s * 5; i++) { if (ok(await state(p))) return; await wait(200); } throw new Error('never: ' + what + ' ' + JSON.stringify(await state(p)).slice(0, 400)); };
  const spot = async (p, x, y) => { await wait(400); return at(p, x, y); }, at = (p, x, y) => inPage(p, (e, [x, y]) => { const m = e.map.svg.getScreenCTM(), q = new DOMPoint(x, -y).matrixTransform(m); return [q.x, q.y]; }, [x, y]);

  const p = await open(false, 1280, 960); await shot(p, 'page-first'); broken = async () => { await shot(p, 'page-broken'); return inPage(p, e => JSON.stringify([e.$('.admin > .err').textContent, e.draft, e.now]).slice(0, 500)); };
  assert(await p.locator('auto-matic-page .guide').isVisible(), 'no first steps'); assert(await inPage(p, e => !!e.map.cells), 'no furniture');
  // a spot by hand: press, drag towards the door, save
  const add = async (name, [x, y], [tx, ty], use) => {
    await click(p, 'Add a spot'); const a = await spot(p, x, y), t = await spot(p, tx, ty); await p.mouse.move(...a); await p.mouse.down(); await p.mouse.move((a[0] + t[0]) / 2, (a[1] + t[1]) / 2); await p.mouse.move(...t); await p.mouse.up();
    await p.locator('auto-matic-page [name=name]').fill(name); if (use) await p.locator('auto-matic-page').getByText('Only to find a pet').click(); if (name === 'Front door') await shot(p, 'page-spot'); await click(p, 'Save spot'); await p.locator('auto-matic-page .edit').waitFor({ state: 'hidden' }); await wait(2600);
  };
  await add('Front door', [2.3, 1.2], [4.6, 0.6]); assert(!await p.locator('auto-matic-page .guide').isVisible(), 'first steps stay');
  await click(p, 'Try it'); await until(p, 'on a round', n => n.round); await until(p, 'back', n => !n.round); await click(p, 'Close');
  await click(p, 'Add a spot'); await p.mouse.click(...await spot(p, 1.5, 2.95)); assert(await p.locator('auto-matic-page p.tight').isVisible(), 'no warning beside the couch'); await click(p, 'Cancel');
  await add('Stairs', [7.0, 2.1], [8.8, 2.1]); await add('Back door', [7.9, 5.4], [8.7, 4.0]); await add('Couch', [2.4, 2.75], [1.9, 3.6], 'pet'); await click(p, 'Close');
  assert.deepEqual(await inPage(p, e => e.plan.spots.map(s => [s.name, s.use])), [['Front door', 'always'], ['Stairs', 'always'], ['Back door', 'always'], ['Couch', 'pet']]);
  // refused by the no-go zone, and the spot stays where it was
  const before = await inPage(p, e => e.plan.spots.find(s => s.name === 'Stairs')); await p.locator('auto-matic-page .chips').getByText('Stairs').click(); await click(p, 'Move'); await p.mouse.click(...await spot(p, 8.8, 2.1)); await click(p, 'Save spot'); await wait(2600); assert.match(await p.locator('auto-matic-page .admin > .err').textContent(), /stairs/); await click(p, 'Cancel');
  assert.deepEqual(await inPage(p, e => e.plan.spots.find(s => s.name === 'Stairs')), before);
  // drive: joystick, a tap, stop, photo, follow, all around, home
  const pad = await p.locator('auto-matic-page .pad').boundingBox(), cx = pad.x + pad.width / 2, cy = pad.y + pad.height / 2; await p.mouse.move(cx, cy); await p.mouse.down(); await p.mouse.move(cx, cy - 50); await wait(2500); const far = await inPage(p, e => e.map.pos[0]); await p.mouse.up(); assert(far > 0.8, 'joystick: ' + far);
  // from behind: it is drawn, and it moves with the robot
  const seen = () => p.locator('auto-matic-page .ride').screenshot(); assert(await p.locator('auto-matic-page .ride').isVisible()); const still = await seen(); assert(still.length > 20000, 'nothing drawn from behind');
  await wait(900); const rest = await inPage(p, e => e.map.pos[0]); await wait(700); assert(Math.abs(await inPage(p, e => e.map.pos[0]) - rest) < 0.02, 'it did not stop'); await until(p, 'a photo after driving', n => n.photo); await p.locator('auto-matic-page .photo img.in').waitFor(); assert.equal(await inPage(p, e => e.side), 'photo', 'the photo after a drive must open');
  await p.mouse.click(...await spot(p, 6.6, 0.4)); await until(p, 'driving', n => n.state === 'driving'); await wait(2500); assert.equal(await inPage(p, e => e.side), 'ride', 'driving must show the view from behind'); assert(!still.equals(await seen()), 'the view from behind stands still'); await shot(p, 'page-driving'); await click(p, 'Stop'); await until(p, 'stopped', n => n.state === 'ready'); const [sx] = await inPage(p, e => e.map.pos); await wait(1200); assert(Math.abs((await inPage(p, e => e.map.pos))[0] - sx) < 0.2, 'stop did not stop it');
  await p.mouse.click(...await spot(p, 3.2, 0.7)); await until(p, 'driving back', n => n.state === 'driving'); await until(p, 'there', n => n.state === 'ready' && n.room === 'Living room');
  await click(p, 'Keep taking photos'); const one = (await state(p)).photo.id; await until(p, 'follow', n => n.photo.id !== one && n.follow); const two = (await state(p)).photo.id; await until(p, 'follow again', n => n.photo.id !== two); await click(p, 'Keep taking photos'); await until(p, 'follow off', n => !n.follow);
  await click(p, 'Older photo'); assert(await inPage(p, e => e.page === e.roll.length - 2), 'no older photo');
  // the other views: each one is another picture; drag turns, the wheel zooms, a double click goes back
  await click(p, 'Follow'); await wait(500); const looks = [await seen()], other = async what => { await wait(500); const s = await seen(); assert(!looks.some(x => x.equals(s)), what + ' shows nothing new'); looks.push(s); };
  await click(p, 'Eye level'); await other('eye level'); await shot(p, 'page-eye'); await click(p, 'Above'); await other('above'); await click(p, 'Behind'); const r = await p.locator('auto-matic-page .ride').boundingBox(); await p.mouse.move(r.x + r.width / 2, r.y + r.height / 2); await p.mouse.wheel(0, 500); await other('zoom'); await p.mouse.down(); await p.mouse.move(r.x + r.width / 2 + 160, r.y + r.height / 2 + 20, { steps: 5 }); await p.mouse.up(); await other('turning'); await shot(p, 'page-turned');
  await click(p, 'Look all around'); await until(p, 'looking', n => n.state === 'look'); await until(p, 'all around', n => n.state === 'ready' && n.around?.shots.length === 8, 60); await wait(1500); await shot(p, 'page-around');
  const dark = await open(true, 1280, 960); await shot(dark, 'page-dark');
  await Promise.all([[320, 640], [390, 844], [844, 390], [820, 1180], [1180, 820], [1920, 1080]].map(async ([w, h]) => { const q = await open(w === 390, w, h, w < 1200); await shot(q, `page-${w}`, true);
    // the view and the joystick fit on the screen together
    const both = await inPage(q, e => { e.$('.eye').scrollIntoView({ block: 'end' }); const a = e.$('.stage').getBoundingClientRect(), b = e.$('.pad').getBoundingClientRect(); return Math.max(a.bottom, b.bottom) - Math.min(a.top, b.top); }); assert(both <= h - (h < 500 ? 0 : 56), `view and joystick need ${both} of ${h}`); await shot(q, `drive-${w}`);
    await click(q, 'Full screen'); await wait(400); const whole = await inPage(q, e => [e.$('.eye'), e.$('.pad'), e.$('.stage')].map(x => { const b = x.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(Math.round); })); assert(whole[1][3] <= h && whole[1][1] >= 0 && whole[2][3] - whole[2][1] > h * 0.4, 'full screen: ' + JSON.stringify(whole)); await shot(q, `full-${w}`); await click(q, 'Leave full screen'); const wide = await inPage(q, e => [...e.shadowRoot.querySelectorAll('main *:not(svg *)')].filter(x => x.getBoundingClientRect().right > innerWidth + 1 && x.offsetParent).map(x => x.className || x.localName)); assert.deepEqual(wide, [], 'too wide at ' + w); await q.context().close(); }));
  await click(p, 'Send home'); await until(p, 'home', n => n.doing === 'docked');
  await p.locator('auto-matic-page .chips').getByText('Back door').click(); await click(p, 'Delete'); await click(p, 'Delete for good'); await wait(3000); assert(!(await inPage(p, e => e.plan.spots.map(s => s.name))).includes('Back door'), 'not deleted');
  assert.deepEqual(await inPage(dark, e => { const h = e._hass; e.hass = { ...h, user: { ...h.user, is_admin: false } }; const r = [e.$('.admin').hidden, !!e.$('auto-matic-card')]; e.hass = h; return r; }), [true, true], 'a guest must see the photos only');
  await b.close(); assert.deepEqual(problems, []); console.log('ok');
})().catch(async e => { console.error(e.stack.slice(0, 1500), await broken?.().catch(() => '')); process.exit(1); });
