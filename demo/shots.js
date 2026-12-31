#!/usr/bin/env node
/* Drives the demo home end to end and takes the pictures for the README. Usage: node demo/shots.js http://127.0.0.1:8199 docs/images */
const pw = require('playwright-core'), path = require('path'), assert = require('assert');
const [, , BASE, OUT] = process.argv, wait = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  let token;
  const api = async (method, url, body, form) => {
    const r = await fetch(BASE + url, { method, headers: { ...(form ? {} : { 'Content-Type': 'application/json' }), ...(token ? { Authorization: 'Bearer ' + token } : {}) }, body: form ? new URLSearchParams(form) : body && JSON.stringify(body) });
    if (!r.ok) throw new Error(`${method} ${url} ${r.status} ${await r.text()}`); return r.json();
  };
  const id = BASE + '/', { auth_code } = await api('POST', '/api/onboarding/users', { client_id: id, name: 'Demo', username: 'demo', password: 'demo-only', language: 'en' });
  const tokens = await api('POST', '/auth/token', null, { grant_type: 'authorization_code', code: auth_code, client_id: id }); token = tokens.access_token;
  await api('POST', '/api/onboarding/core_config', {}); await api('POST', '/api/onboarding/analytics', {}); await api('POST', '/api/onboarding/integration', { client_id: id, redirect_uri: id });
  const have = await api('GET', '/api/config/config_entries/entry'); if (have.some(e => e.domain === 'auto_matic')) throw new Error('Start with a fresh demo folder'); await api('POST', '/api/config/config_entries/flow', { handler: 'matic_robot' }); await wait(500); let flow = await api('POST', '/api/config/config_entries/flow', { handler: 'auto_matic' }); const step = async data => { flow = await api('POST', '/api/config/config_entries/flow/' + flow.flow_id, data); assert(!flow.errors || !Object.keys(flow.errors).length, JSON.stringify(flow.errors)); };
  await step({ robot: 'vacuum.demo_robot', photos: true, rooms: ['Living room', 'Office'], room_spots: true });
  await step({ alarm_mode: 'built_in' }); await step({ doors: ['binary_sensor.back_door'], exit_delay: 0, entry_delay: 0 }); await step({ checks_tell: 'odd' }); await step({ ai_task: 'ai_task.demo_eyes', person_alarm: true }); assert.equal(flow.type, 'create_entry');
  const entry = flow.result.entry_id, page = async name => { flow = await api('POST', '/api/config/config_entries/options/flow', { handler: entry }); flow = await api('POST', '/api/config/config_entries/options/flow/' + flow.flow_id, { next_step_id: name }); }, answer = async data => { flow = await api('POST', '/api/config/config_entries/options/flow/' + flow.flow_id, data); };
  await page('place'); await answer({ name: 'Front door', use: 'always' }); assert.equal(flow.errors.base, 'on_dock');
  await api('POST', '/api/states/vacuum.demo_robot', { state: 'idle' }); await answer({ name: 'Kitchen', use: 'always' }); assert.equal(flow.errors.base, 'not_saved'); await answer({ name: 'Front door', use: 'always' }); assert.equal(flow.type, 'create_entry', JSON.stringify(flow));
  await page('robot'); await answer({ robot: 'vacuum.demo_robot', spots: ['Front door', 'Kitchen', 'Back door', 'Hallway'], rooms: ['Living room', 'Office'], room_spots: true }); assert.equal(flow.type, 'create_entry'); await wait(1000);
  const state = async e => (await api('GET', '/api/states/' + e)), call = (d, s, b) => api('POST', `/api/services/${d}/${s}`, b);
  const done = async () => { for (let i = 0; i < 90; i++) { const s = await state('sensor.automatic_status'); if (['done', 'failed', 'stopped'].includes(s.state)) return s; await wait(500); } throw new Error('never finished'); };

  const b = await pw.chromium.launch({ executablePath: process.env.CHROMIUM || undefined }), problems = [];
  const open = async (dark, w = 430, h = 900) => {
    const c = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, colorScheme: dark ? 'dark' : 'light' }), p = await c.newPage(); p.on('pageerror', e => /auto_matic/.test(e.stack || '') && problems.push(e.message));
    await p.addInitScript(t => localStorage.setItem('hassTokens', t), JSON.stringify({ ...tokens, hassUrl: BASE, clientId: id, expires: Date.now() + 1.7e6 })); await p.goto(BASE + '/lovelace/0'); const keep = p.getByText('Confirm', { exact: true }).last(); await p.locator('auto-matic-card h2').or(keep).first().waitFor({ timeout: 20000 }); if (await keep.isVisible()) await keep.click(); await p.locator('auto-matic-card h2').waitFor({ timeout: 15000 }); return p;
  };
  const light = await open(false), dark = await open(true), shot = async (p, name) => { await p.evaluate(() => scrollTo(0, 0)); await wait(500); return p.locator('auto-matic-card').screenshot({ path: path.join(OUT, name + '.png') }); };
  await light.getByRole('button', { name: 'Quick look' }).click(); await done(); await wait(800);
  await light.getByRole('button', { name: 'Arm away' }).click(); await wait(500); assert.equal((await state('alarm_control_panel.automatic_alarm')).state, 'armed_away');
  await call('input_boolean', 'turn_on', { entity_id: 'input_boolean.someone_in_the_kitchen' }); await call('input_boolean', 'turn_on', { entity_id: 'input_boolean.back_door' }); await wait(3500); await shot(dark, 'on-its-way');
  const end = await done(); assert.equal(end.attributes.person, 'Kitchen', JSON.stringify(end.attributes)); assert.equal((await state('alarm_control_panel.automatic_alarm')).state, 'triggered'); await light.getByRole('button', { name: 'Disarm' }).click(); await wait(1500);
  for (const [p, n] of [[light, 'gallery-light'], [dark, 'gallery-dark']]) { assert(await p.evaluate(() => { const r = [...document.querySelectorAll('*')]; const find = n => { for (const e of n.querySelectorAll('*')) { if (e.localName === 'auto-matic-card') return e; if (e.shadowRoot) { const f = find(e.shadowRoot); if (f) return f; } } }; const i = [...find(document).shadowRoot.querySelectorAll('.tile img')]; return r.length && i.length > 5 && i.slice(0, 6).every(x => x.naturalWidth > 0); }), n + ': tiles did not load'); await shot(p, n); }
  await dark.locator('.tile.person').first().click(); await wait(700); await shot(dark, 'person'); assert.match(await dark.locator('.cap b').textContent(), /Kitchen · Person/); await dark.getByRole('button', { name: 'False alarm' }).click();
  await dark.locator('[data-do=play]').click(); await wait(600);
  const film = await dark.locator('.stage').evaluate(async s => { let last = '', still = 0, worst = 0; for (let i = 0; i < 60; i++) { await new Promise(r => setTimeout(r, 50)); const now = [...s.children].map(i => i.src.slice(-20) + getComputedStyle(i).opacity).join(); still = now === last ? still + 50 : 0; worst = Math.max(worst, still); last = now; } return worst; });
  assert(film <= 250, `the movie stood still for ${film} ms`);
  await dark.getByRole('button', { name: 'All runs' }).click(); await call('input_boolean', 'turn_on', { entity_id: 'input_boolean.dog_on_the_couch' });
  await dark.getByRole('button', { name: 'Find pet' }).click(); await wait(1500); const pet = await done(); assert.equal(pet.attributes.last_area, 'Living room', JSON.stringify(pet.attributes)); await wait(1200);
  await dark.locator('.tile', { hasText: 'Pet' }).first().click(); await wait(900); assert.match(await dark.locator('.cap b').textContent(), /Living room · Pet/); await shot(dark, 'pet');
  const small = await open(false, 320, 700); const wide = await small.locator('auto-matic-card').evaluate(c => [...c.shadowRoot.querySelectorAll('*')].filter(e => e.getBoundingClientRect().right > innerWidth + 1).length); assert.equal(wide, 0, 'too wide at 320');
  await b.close(); assert.deepEqual(problems, []); console.log('ok, longest hold', film, 'ms');
})().catch(e => { console.error(e.message.slice(0, 1500)); process.exit(1); });
