/* The AutoMatic page in the sidebar: drive the robot, see through its camera, look all around and place photo spots on the map. No libraries, no build step.
   Someone who is not an administrator sees only the watchdog and its photos. */
import { FloorMap, inside } from './map.js';
import { stick } from './stick.js';
import { around } from './around.js';
import { chase } from './chase.js';

const DOING = { docked: 'On its dock', returning: 'Driving home', cleaning: 'Cleaning', paused: 'Clean paused' }, STATE = { driving: 'Driving', photo: 'Taking a photo' };
const NEAR_M = 0.45, BLOCKED = { edge: 'Stopped: no-go zone, stairs or the edge of its map ahead', close: 'Stopped: something in front of it', stuck: 'Stopped: it does not get any further' }; // the server slows it down from the same distance
const clock = t => new Date(t).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', second: '2-digit' });
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids.filter(Boolean)); return e; };
const ICON = {
  stop: 'M7 7h10v10H7z', home: 'M4 11l8-7 8 7M6 10v9h12v-9', photo: 'M4 8h3l2-3h6l2 3h3v11H4zM12 10a3.5 3.5 0 100 7 3.5 3.5 0 000-7z', follow: 'M5 12a7 7 0 0112-5l2 2M19 4v5h-5M19 12a7 7 0 01-12 5l-2-2M5 20v-5h5',
  look: 'M12 6c5 0 9 1.8 9 4s-4 4-9 4-9-1.8-9-4 4-4 9-4zM9 18l3-3M9 18l3 3', add: 'M12 5v14M5 12h14', back: 'M15 5l-7 7 7 7', next: 'M9 5l7 7-7 7', fit: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5',
};
const icon = n => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[n]}"/></svg>`;

const HTML = `<link rel="stylesheet" href="${new URL('./page.css', import.meta.url)}">
<header class="bar"><ha-menu-button></ha-menu-button><h1>AutoMatic</h1></header>
<main>
  <div class="admin" hidden>
    <div class="now"><p class="doing" role="status"></p><span class="battery"></span><button data-do="stop" class="danger">${icon('stop')}Stop</button><button data-do="home">${icon('home')}Send home</button></div>
    <p class="err" role="alert" hidden></p>
    <section class="guide" hidden aria-labelledby="guide"><h2 id="guide">Where should it look in an alarm?</h2>
      <ol><li><b>Choose Add a spot.</b> Start with your front door, then other doors and the stairs. In an alarm the robot goes there first.</li><li><b>Press where it should stand and drag towards the door.</b> Leave it some room to turn.</li><li><b>Save it, then choose Try it.</b> It finds its own way, around furniture and whatever stands there, and shows you the photo.</li></ol>
      <p class="off" hidden>Photo trips are still off for this robot. Turn them on under Settings, Devices &amp; services, AutoMatic, Configure, Rooms and places.</p></section>
    <div class="desk">
      <section class="plan" aria-label="Map">
        <div class="paper"><svg class="floor" preserveAspectRatio="xMidYMid meet" role="group" aria-label="Floor plan"></svg><p class="wait">Loading the map</p>
          <p class="hint"></p><button class="round fit" data-do="fit" aria-label="Show the whole floor">${icon('fit')}</button></div>
        <div class="under"><button data-do="add" class="main">${icon('add')}Add a spot</button><div class="chips" role="group" aria-label="Your spots"></div></div>
        <form class="edit" hidden><label>Name<input name="name" maxlength="60" required autocomplete="off" placeholder="Front door" list="names"></label><datalist id="names"><option>Front door</option><option>Back door</option><option>Garage door</option><option>Stairs</option><option>Hallway</option></datalist>
          <fieldset><legend>When should it go there?</legend><label><input type="radio" name="use" value="always" checked><span>In an alarm and on every round</span></label><label><input type="radio" name="use" value="pet"><span>Only to find a pet</span></label></fieldset>
          <label class="way">Direction<input type="range" name="h" min="0" max="355" step="5"></label>
          <p class="tight" role="status" hidden>Something stands close to this place, so it may not be able to turn here. A little more room works better.</p>
          <div class="row"><button type="button" data-do="here">Use where it stands now</button><span class="gap"></span><button type="button" data-do="cancel">Cancel</button><button class="main" type="submit">Save spot</button></div></form>
        <div class="spot" hidden><div><h3></h3><p></p></div><div class="row"><button data-do="close">Close</button><button data-do="forget" class="quiet">Delete</button><button data-do="move">Move</button><button data-do="try" class="main">Try it</button></div></div>
      </section>
      <section class="eye" aria-label="Camera">
        <div class="stage"><canvas class="ride" role="img" aria-label="The robot from behind, on its map"></canvas><button class="pip" data-do="see-photo" aria-label="Show the newest photo" hidden><img alt=""></button><div class="photo" hidden><img alt="" hidden><img alt="" hidden></div><canvas class="all" tabindex="0" role="img" aria-label="View all around. Drag or use the arrow keys to look, plus and minus to zoom" hidden></canvas>
          <div class="views" role="group" aria-label="Look from"><button data-do="view" data-v="behind" aria-pressed="true">Behind</button><button data-do="view" data-v="eye" aria-pressed="false">Eye level</button><button data-do="view" data-v="above" aria-pressed="false">Above</button></div>
          <div class="older" hidden><button class="round" data-do="older" aria-label="Older photo">${icon('back')}</button><button class="round" data-do="newer" aria-label="Newer photo">${icon('next')}</button></div>
          <button class="round full" data-do="full" aria-label="Full screen" aria-pressed="false">${icon('fit')}</button>
          <p class="none">Loading the map</p><p class="cap"><b></b><span></span></p></div>
        <div class="tabs" role="group" aria-label="What to show"><button data-do="see-ride" aria-pressed="true">Follow</button><button data-do="see-photo" aria-pressed="false">Photo</button><button data-do="see-all" aria-pressed="false">All around</button></div>
        <div class="hand"><div class="pad" tabindex="0" role="application" aria-label="Joystick. Hold and drag to drive, or use the arrow keys. Let go to stop"><i></i></div>
          <div class="acts"><button data-do="photo">${icon('photo')}Photo</button><button data-do="follow" aria-pressed="false">${icon('follow')}Keep taking photos</button><button data-do="look">${icon('look')}Look all around</button><label class="slow"><input type="checkbox">Drive slowly</label></div></div>
        <p class="small"><b>Follow</b> shows the robot on its own live map, so you see walls and furniture coming. Drag to look around it, pinch or scroll to zoom, double tap to go back. Close to them it slows down and stops. When you let go, it takes a photo and shows it. Something that was moved or put down since it made its map is not there, so look out for it. On a computer, click the joystick and use the arrow keys.</p>
      </section>
    </div>
  </div>
  <auto-matic-card></auto-matic-card>
</main>`;

class AutoMaticPage extends HTMLElement {
  set hass(h) { this._hass = h; if (this.shadowRoot) this.pass(); }
  set narrow(v) { this._narrow = v; if (this.shadowRoot) this.pass(); }
  set panel(_) {}
  connectedCallback() { if (!this.shadowRoot) this.build(); if (this.admin) this.tune(); if (this.side === 'ride') this.ride?.show(true); }
  disconnectedCallback() { this.off?.then(f => f(), () => {}); this.off = null; this.letGo?.(); this.letGo = null; this.view?.clear(); this.viewed = ''; this.ride?.show(false); }
  get admin() { return !!this._hass?.user?.is_admin; }

  build() {
    const root = this.attachShadow({ mode: 'open' }); root.innerHTML = HTML; this.$ = q => root.querySelector(q); this.now = {}; this.links = new Map(); this.roll = []; this.side = 'ride';
    this.map = new FloorMap(this.$('.floor'), { tap: (x, y) => this.tapped(x, y), aim: (x, y) => this.aimed(x, y), pick: n => this.pick(n) });
    root.addEventListener('click', e => { const b = e.target.closest('[data-do]'); if (b) this.press(b.dataset.do, b); });
    this.$('.edit').addEventListener('submit', e => { e.preventDefault(); this.save(); });
    this.$('.edit [name=h]').addEventListener('input', e => { if (this.draft) { this.draft.h = +e.target.value; this.map.draw(); } });
    const slow = this.$('.slow input'); slow.checked = localStorage.getItem('auto-matic-slow') === '1'; slow.addEventListener('change', () => localStorage.setItem('auto-matic-slow', slow.checked ? '1' : ''));
    root.addEventListener('keydown', e => { if (e.key === 'Escape' && this.$('.eye').classList.contains('whole')) this.press('full', this.$('.full')); });
    this.pass(); this.paint(); this.hint(); this.see('ride');
  }
  /* Home Assistant's own menu button and our card live in here too */
  pass() { const m = this.$('ha-menu-button'); m.hass = this._hass; m.narrow = this._narrow; const c = this.$('auto-matic-card'); if (c.setConfig && !c.config) c.setConfig({ page: true }); c.hass = this._hass; this.$('.admin').hidden = !this.admin; if (this.admin && this.isConnected) this.tune(); }

  tune() {
    this.letGo ||= stick(this.$('.pad'), (forward, turn) => this.ask('joystick', { forward, turn }), () => this.$('.slow input').checked);
    if (this.off) return;
    this.off = this._hass.connection.subscribeMessage(m => this.news(m), { type: 'auto_matic/drive' }); this.off.catch(e => { this.off = null; this.fail(e); });
  }
  async ask(what, data = {}) { try { await this._hass.callWS({ type: `auto_matic/drive/${what}`, ...data }); return true; } catch (e) { this.fail(e); return false; } }
  fail(e) { const p = this.$('.err'); p.hidden = false; p.textContent = e?.message || 'That did not work. Try again'; clearTimeout(this.failT); this.failT = setTimeout(() => { p.hidden = true; }, 9000); }

  news(m) {
    if ('at' in m) { this.map.robot(m.at); this.ride?.robot(m.at); if (this.side === 'ride') this.caption(); }
    else if ('plan' in m) { this.plan = m.plan; this.$('.wait').hidden = m.plan.rooms.length > 0; this.map.plan(m.plan); this.ride?.map(m.plan, this.map.cells); this.see(this.side); this.chips(); this.hint(); }
    else if ('marks' in m) { this.map.furniture(m.marks); if (this.plan) this.ride?.map(this.plan, this.map.cells); }
    else { this.now = m; this.paint(); }
  }

  paint() {
    const n = this.now, round = n.round, shots = n.around?.shots.length || 0, fresh = n.state === 'look' && Date.now() - Date.parse(n.around?.at || 0) < 40000, busy = round || ['cleaning', 'paused'].includes(n.doing) || n.doing == null;
    this.$('.doing').textContent = round ? 'On a round' : n.state === 'look' ? `Looking all around, photo ${Math.min(8, (fresh ? shots : 0) + 1)} of 8` : n.blocked ? BLOCKED[n.blocked] : STATE[n.state] || DOING[n.doing] || (n.doing === 'out' ? `Standing in ${n.room || 'your home'}` : 'Connecting');
    this.$('.battery').textContent = n.battery == null ? '' : `${n.battery}%`; this.classList.toggle('busy', busy);
    if (n.state === 'error' && n.error && n.error !== this.told) this.fail({ message: n.error }); this.told = n.state === 'error' ? n.error : null;
    for (const d of ['photo', 'follow', 'look']) this.$(`.acts [data-do=${d}]`).disabled = busy || (d === 'look' && n.doing === 'docked');
    this.$('.pad').setAttribute('aria-disabled', busy); this.$('[data-do=stop]').disabled = !round && !n.follow && !['driving', 'look', 'photo'].includes(n.state); this.$('[data-do=home]').disabled = !round && (n.doing === 'docked' || (n.doing === 'returning' && n.state !== 'driving'));
    this.$('[data-do=follow]').setAttribute('aria-pressed', !!n.follow); this.$('.guide .off').hidden = !n.photos_off; this.$('div.spot [data-do=try]').disabled = busy;
    if (n.doing !== 'out' || n.state !== 'driving') { if (n.state !== 'driving') this.map.target(null); }
    // driving: the view from behind. Standing still again: the photo it took there
    if (n.state === 'driving' && !this.drove) { this.drove = true; if (this.side !== 'ride') this.see('ride'); }
    this.photo(); this.all();
  }

  /* a short signed link: the picture itself needs a login */
  link(path) {
    const old = this.links.get(path); if (old && Date.now() - old.at < 240000) return old.url;
    const url = this._hass.callWS({ type: 'auth/sign_path', path, expires: 300 }).then(r => this._hass.hassUrl ? this._hass.hassUrl(r.path) : r.path);
    url.catch(() => this.links.delete(path)); this.links.set(path, { at: Date.now(), url }); return url;
  }
  async photo() {
    const p = this.now.photo; if (!p || p.id === this.shown) return; this.shown = p.id;
    try {
      const [a, b] = this.$('.photo').children; const url = await this.link(p.url); if (this.shown !== p.id) return; b.src = url; await b.decode(); if (this.shown !== p.id) return;
      b.hidden = false; this.$('.photo').append(a); a.classList.remove('in'); b.classList.add('in'); this.at = p.at; this.$('.pip img').src = url; this.roll = [...this.roll, { at: p.at, url }].slice(-20); this.page = this.roll.length - 1; const stopped = this.drove && this.now.state !== 'driving' && this.side === 'ride'; if (this.now.state !== 'driving') this.drove = false; this.see(stopped ? 'photo' : this.side);
    } catch { if (this.shown === p.id) this.shown = null; }
  }
  /* back and forth through the photos taken since this page was opened */
  turn(step) {
    const p = this.roll[this.page + step]; if (!p) return; this.page += step; const now = this.$('.photo img.in'); if (now) now.src = p.url; this.at = p.at; this.caption();
  }
  caption() {
    this.$('[data-do=older]').disabled = !this.page; this.$('[data-do=newer]').disabled = this.page >= this.roll.length - 1; this.$('.older').hidden = this.side !== 'photo' || this.roll.length < 2;
    if (this.side === 'ride') {
      const at = this.map.pos, room = at && this.plan?.rooms.find(r => inside(r.b, at[0], at[1])), near = !!at && this.now.doing === 'out' && this.map.ahead() < NEAR_M;
      this.$('.cap').hidden = !room; this.$('.cap b').textContent = room?.name || ''; this.$('.cap span').textContent = near ? 'Something close ahead' : ''; this.$('.cap').classList.toggle('near', near); return;
    }
    this.$('.cap').classList.remove('near');
    const all = this.side === 'all', at = all ? this.now.around?.at : this.at; this.$('.cap').hidden = !at; if (!at) return;
    const day = new Date(at).toDateString() === new Date().toDateString() ? '' : `${new Date(at).toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' })}, `;
    this.$('.cap b').textContent = all ? 'All around' : 'Photo'; this.$('.cap span').textContent = `${day}${clock(at)}`;
  }

  async all() {
    const shots = this.now.around?.shots || [], sig = shots.map(p => p.url).join(); this.$('.stage').classList.toggle('empty', this.side === 'all' && !shots.length);
    if (this.side !== 'all' || !sig || sig === this.viewed) return; const same = this.viewed && sig.startsWith(this.viewed); this.viewed = sig; const cv = this.$('.all');
    try {
      this.view ||= around(cv); if (!this.view) throw new Error('This device cannot show the view all around');
      const imgs = await Promise.all(shots.map(async p => { const i = new Image(); i.crossOrigin = 'anonymous'; i.src = await this.link(p.url); await i.decode(); return i; }));
      if (sig === this.viewed && this.side === 'all') { this.view.show(shots.map((p, i) => ({ ...p, img: imgs[i] })), !same); this.caption(); }
    } catch (e) { if (sig === this.viewed) this.fail({ message: e.name === 'EncodingError' ? 'These photos are gone. Look all around again' : e.message }); }
  }
  see(side) {
    const turned = side !== this.side; this.side = side; const all = side === 'all', ride = side === 'ride'; this.$('.photo').hidden = side !== 'photo'; this.$('.ride').hidden = !ride; this.$('.pip').hidden = !ride || !this.at; this.$('.views').hidden = !ride; this.$('[data-do=see-ride]').setAttribute('aria-pressed', ride);
    if (ride && this.ride === undefined) { try { this.ride = chase(this.$('.ride')); } catch { this.ride = null; } if (this.ride && this.plan) this.ride.map(this.plan, this.map.cells); this.ride?.robot(this.map.pos); this.ride?.show(true); } else if (turned) this.ride?.show(ride);
    this.$('.all').hidden = !all; this.$('[data-do=see-photo]').setAttribute('aria-pressed', side === 'photo'); this.$('[data-do=see-all]').setAttribute('aria-pressed', all);
    this.$('.none').hidden = ride ? !!this.ride && !!this.plan?.rooms.length : all ? !!this.now.around : !!this.at; this.$('.none').textContent = ride ? (this.ride ? 'Loading the map' : 'This device cannot show the view from behind. Use the map.') : all ? 'No view yet. Drive it to an open place, then choose Look all around.' : 'No photo yet. Choose Photo to take one.'; if (!all) { this.view?.clear(); this.viewed = ''; } this.caption(); this.all();
  }

  /* ── spots ── */
  mine() { return (this.plan?.spots || []).filter(s => s.use); }
  chips() {
    const l = this.mine(); this.$('.guide').hidden = l.some(s => s.use === 'always') || !this.plan?.rooms.length;
    this.$('.chips').replaceChildren(...l.map(s => { const b = el('button', { type: 'button', className: s.use, textContent: s.name }); b.dataset.do = 'pick'; b.dataset.name = s.name; b.setAttribute('aria-pressed', s.name === this.chosen); return b; }));
    if (this.chosen && !this.plan.spots.some(s => s.name === this.chosen)) this.pick(null);
  }
  hint() { this.$('.hint').textContent = !this.plan?.rooms.length ? '' : this.draft ? (this.draft.x == null ? 'Press where it should stand, then drag towards what it should see' : 'Drag from the spot to turn it') : 'Tap a room to send it there'; }
  pick(name) {
    if (this.draft) return; this.chosen = this.map.chosen = name; const s = this.plan?.spots.find(x => x.name === name), box = this.$('div.spot'); box.hidden = !s; this.map.draw(); this.chips(); this.sure(false); if (!s) return;
    box.querySelector('h3').textContent = s.name; box.querySelector('p').textContent = { always: 'It goes there first, in an alarm and on every round.', pet: 'It goes there to find a pet.' }[s.use] || 'AutoMatic does not use this spot yet. Choose Move to add it.';
  }
  sure(on) { const b = this.$('[data-do=forget]'); b.dataset.sure = on ? '1' : ''; b.textContent = on ? 'Delete for good' : 'Delete'; }
  edit(spot) {
    this.pick(null); const f = this.$('.edit'); this.draft = this.map.draft = spot; this.map.placing = !!spot; this.$('.paper').classList.toggle('placing', !!spot); f.hidden = !spot; this.$('.under').hidden = !!spot; this.map.draw(); this.hint(); if (!spot) return; requestAnimationFrame(() => { const hidden = this.$('.now').getBoundingClientRect().bottom + 8 - this.$('.paper').getBoundingClientRect().top; if (hidden > 0) scrollBy(0, -hidden); });
    f.reset(); f.elements.name.value = spot.old || ''; f.elements.name.readOnly = !!spot.old; f.querySelector(`[value=${spot.use || 'always'}]`).checked = true; f.elements.h.value = ((spot.h % 360) + 360) % 360; this.check();
  }
  check() { const d = this.draft; d.tight = d.x != null && this.map.tight(d.x, d.y); this.$('.tight').hidden = !d.tight; this.$('.edit [name=h]').value = ((d.h % 360) + 360) % 360; this.map.draw(); this.hint(); }
  tapped(x, y) {
    const known = this.plan?.rooms.some(r => inside(r.b, x, y)); if (!known) return this.fail({ message: 'Choose a place inside a room' });
    if (this.draft) { Object.assign(this.draft, { x: +x.toFixed(2), y: +y.toFixed(2) }); return this.check(); }
    this.pick(null); this.map.target([x, y]); this.ask('go', { x: +x.toFixed(2), y: +y.toFixed(2) }).then(ok => { if (!ok) this.map.target(null); });
  }
  aimed(x, y) { const d = this.draft; if (!d || d.x == null || Math.hypot(x - d.x, y - d.y) < 0.15) return; d.h = Math.round(Math.atan2(y - d.y, x - d.x) * 180 / Math.PI); this.check(); }
  async save() {
    const d = this.draft, f = this.$('.edit').elements, go = this.$('.edit [type=submit]'); if (d.x == null) return this.fail({ message: 'First press on the map where it should stand' });
    go.disabled = true; const name = f.name.value.trim(), ok = await this.ask('save', { name, x: d.x, y: d.y, heading: d.h, use: this.$('.edit [name=use]:checked').value }); go.disabled = false; if (!ok) return;
    this.edit(null); this.want = name; setTimeout(() => { if (this.want === name && !this.draft) this.pick(name); this.want = null; }, 2300);
  }

  async press(what, b) {
    switch (what) {
      case 'fit': return this.map.whole();
      case 'add': return this.edit({ x: null, y: null, h: 90 });
      case 'cancel': return this.edit(null);
      case 'close': return this.pick(null);
      case 'here': { const at = this.map.pos; if (!at) return this.fail({ message: 'Its position is not known yet' }); Object.assign(this.draft, { x: +at[0].toFixed(2), y: +at[1].toFixed(2), h: Math.round(at[2] || 0) }); return this.check(); }
      case 'pick': return this.pick(b.dataset.name === this.chosen ? null : b.dataset.name);
      case 'move': { const s = this.plan.spots.find(x => x.name === this.chosen); return this.edit({ old: s.name, x: s.x, y: s.y, h: s.h, use: s.use }); }
      case 'try': return this.ask('try', { name: this.chosen });
      case 'forget': if (!b.dataset.sure) return this.sure(true); if (await this.ask('forget', { name: this.chosen })) this.pick(null); return;
      case 'view': this.$('.views').querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b)); return this.ride?.look(b.dataset.v);
      case 'older': return this.turn(-1);
      case 'newer': return this.turn(1);
      case 'full': { const on = this.$('.eye').classList.toggle('whole'); b.setAttribute('aria-pressed', on); b.setAttribute('aria-label', on ? 'Leave full screen' : 'Full screen'); return; }
      case 'see-ride': return this.see('ride');
      case 'see-photo': return this.see('photo');
      case 'see-all': return this.see('all');
      case 'follow': this.see('photo'); return this.ask('follow', { on: !this.now.follow });
      case 'photo': this.see('photo'); return this.ask('photo');
      case 'look': if (await this.ask('look')) this.see('all'); return;
      case 'stop': return this.ask(this.now.round ? 'home' : 'stop');
      default: return this.ask(what);
    }
  }
}
customElements.get('auto-matic-page') || customElements.define('auto-matic-page', AutoMaticPage);
