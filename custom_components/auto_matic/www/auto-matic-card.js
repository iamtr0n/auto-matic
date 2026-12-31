/* AutoMatic card: what the robot is doing, start and stop, and the photos of every run. No libraries, theme colours only. */
const LABEL = { idle: 'On its dock', quick_look: 'Quick look', closer_look: 'Closer look', patrol: 'Patrol', find_pet: 'Looking for your pet', done: 'On its dock', stopped: 'Stopped', failed: 'Could not look', unavailable: 'Not available' };
const ALARM = { disarmed: 'Disarmed', arming: 'Arming…', armed_home: 'Armed home', armed_away: 'Armed away', pending: 'Disarm now', triggered: 'ALARM' };
const BUSY = ['quick_look', 'closer_look', 'patrol', 'find_pet'], STEP = 420, AHEAD = 4;
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids.filter(k => k !== null)); return e; };
const many = n => n === 1 ? '1 photo' : `${n} photos`;
const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

/* One photo melts into the next at a steady speed. The next four are loaded ahead; a late or broken one is skipped, never waited for. */
class Film {
  constructor(box, load, seen) { this.load = load; this.seen = seen; this.run = 0; this.on = false; this.a = el('img', { alt: '' }); this.b = el('img', { alt: '' }); box.append(this.a, this.b); }
  async melt(url, ms) {
    this.b.src = url; await this.b.decode(); [this.a, this.b] = [this.b, this.a]; this.a.style.zIndex = 2; this.b.style.zIndex = 1;
    if (ms) await this.a.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms }).finished; this.a.style.opacity = 1;
  }
  async still(photo) { const mine = ++this.run; this.on = false; this.seen(photo); const url = await this.load(photo); if (mine === this.run) await this.melt(url, 0); }
  stop() { this.run++; this.on = false; }
  async play(photos, from) {
    const mine = ++this.run; this.on = true;
    for (let i = Math.max(0, photos.indexOf(from)); mine === this.run; i = (i + 1) % photos.length) {
      if (document.hidden) { await new Promise(r => setTimeout(r, 500)); continue; }
      for (let k = 1; k <= Math.min(AHEAD, photos.length - 1); k++) this.load(photos[(i + k) % photos.length]).catch(() => {});
      try {
        const url = await Promise.race([this.load(photos[i]), new Promise((_, no) => setTimeout(no, 4000, new Error('late')))]);
        if (mine !== this.run) return; this.seen(photos[i]); await this.melt(url, STEP);
      } catch { await new Promise(r => setTimeout(r, 60)); }
    }
  }
}

class AutoMaticCard extends HTMLElement {
  static getStubConfig() { return {}; }
  setConfig(config) { this.config = config || {}; }
  getCardSize() { return 8; }
  connectedCallback() { if (!this.shadowRoot) this.build(); }
  disconnectedCallback() { this.film?.stop(); }

  build() {
    const root = this.attachShadow({ mode: 'open' });
    root.innerHTML = `<style>
      :host{--hot:var(--error-color,#d93025);--line:var(--divider-color,rgba(127,127,127,.3));--soft:var(--secondary-background-color,rgba(127,127,127,.12));display:block}
      ha-card{display:block;padding:16px;background:var(--ha-card-background,var(--card-background-color));color:var(--primary-text-color);border-radius:var(--ha-card-border-radius,12px);overflow:hidden}
      [hidden]{display:none!important}
      .top{display:flex;align-items:center;gap:12px}.top>div{flex:1;min-width:0}h2{margin:0;font-size:21px;font-weight:700;letter-spacing:-.01em}.top p,.meta{margin:2px 0 0;color:var(--secondary-text-color);font-size:13px}
      .tag{padding:5px 10px;border-radius:9px;background:var(--soft);font-size:12.5px;font-weight:600;white-space:nowrap}.tag.hot,.hot .tag{background:var(--hot);color:#fff}
      button{font:600 14px/1.2 inherit;font-family:inherit;min-height:44px;padding:0 14px;border-radius:12px;border:1px solid var(--line);background:none;color:inherit;cursor:pointer;touch-action:manipulation}
      button:hover{background:var(--soft)}button:active{transform:scale(.98)}button:focus-visible,input:focus-visible{outline:2px solid var(--primary-color);outline-offset:2px}button:disabled{opacity:.45;cursor:default}
      button.main{background:var(--primary-color);border-color:var(--primary-color);color:var(--text-primary-color,#fff)}button.end{color:var(--hot)}
      .row{display:flex;gap:8px;margin:14px 0}.row button{flex:1}.row .main{flex:1.6}.arm{margin-top:-6px}
      .run{margin-top:20px}.run header{display:flex;align-items:center;gap:10px;margin-bottom:8px}.run header div{flex:1;min-width:0}.run h3{margin:0;font-size:16px}.play{width:44px;padding:0;border-radius:50%}
      .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(104px,1fr));gap:5px}
      .tile{position:relative;aspect-ratio:17/14;min-height:0;padding:0;border:0;border-radius:10px;overflow:hidden;background:var(--soft)}.tile img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
      .tile b{position:absolute;inset:auto 0 0;padding:16px 8px 6px;text-align:left;font-size:12px;color:#fff;background:linear-gradient(transparent,rgba(0,0,0,.8));white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .tile i{position:absolute;top:5px;right:5px;padding:3px 7px;border-radius:7px;font:600 11px inherit;font-style:normal;color:#fff;background:rgba(0,0,0,.66)}.tile.person{box-shadow:0 0 0 2px var(--hot)}.tile.person i{background:var(--hot)}
      .stage{position:relative;aspect-ratio:17/14;margin-top:14px;border-radius:12px;overflow:hidden;background:#000}.stage img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;opacity:0}
      .cap{display:flex;justify-content:space-between;gap:10px;margin-top:9px;font-size:13px;font-variant-numeric:tabular-nums}.cap span{color:var(--secondary-text-color)}.note{margin:4px 0 0;font-size:13px;min-height:18px;color:var(--secondary-text-color)}
      input{width:100%;height:32px;margin:4px 0;accent-color:var(--primary-color)}.err{color:var(--hot);font-size:13px;margin:8px 0 0}
      button{transition:background-color .15s,transform .15s cubic-bezier(.22,1,.36,1)}
      @media (prefers-reduced-motion:no-preference){.run,.view:not([hidden]),.row button{animation:rise .45s cubic-bezier(.22,1,.36,1) both}.run:nth-child(2){animation-delay:.06s}.run:nth-child(n+3){animation-delay:.12s}}
      @keyframes rise{from{opacity:0;transform:translateY(10px)}}
    </style><ha-card><div class="top"><div><h2>AutoMatic</h2><p aria-live="polite"></p></div><span class="tag"></span><button data-do="page" hidden>Map and controls</button></div>
      <div class="home"><div class="row go"></div><div class="row arm"></div><p class="err" role="alert" hidden></p><div class="runs"></div></div>
      <div class="view" hidden><div class="stage"></div><div class="cap"><b></b><span></span></div><p class="note"></p><input type="range" min="0" value="0" aria-label="Place in the photos">
        <div class="row"><button data-do="back">All runs</button><button data-do="prev" aria-label="Photo before">‹</button><button class="main" data-do="play">Play</button><button data-do="next" aria-label="Next photo">›</button></div>
        <div class="row judge"><button data-do="real">Real</button><button data-do="false">False alarm</button></div></div></ha-card>`;
    this.$ = s => root.querySelector(s); this.links = new Map();
    this.film = new Film(this.$('.stage'), p => this.link(this.open, p, 'mid'), p => this.caption(p));
    root.addEventListener('click', e => { const b = e.target.closest('button'); if (b) this.press(b.dataset); });
    this.$('input').addEventListener('input', e => { this.film.still(this.open.photos[+e.target.value]); this.knob(); });
    if (this._hass) this.paint();
  }

  set hass(hass) { this._hass = hass; if (this.shadowRoot) this.paint(); }

  /* entity ids can be renamed, so they are found by what they belong to */
  find(domain, key) {
    const all = Object.values(this._hass.entities || {}).filter(e => e.platform === 'auto_matic' && e.entity_id.startsWith(domain + '.'));
    return (all.find(e => e.translation_key === key) || {}).entity_id;
  }

  paint() {
    const id = this.config.entity || this.find('sensor', 'status'), s = id && this._hass.states[id];
    if (!s) { this.$('.top p').textContent = 'Set up AutoMatic under Devices & services'; return; }
    const a = s.attributes, busy = BUSY.includes(s.state), alarm = a.alarm && this._hass.states[a.alarm], own = alarm && this._hass.entities?.[a.alarm]?.platform === 'auto_matic';
    const sig = JSON.stringify([s.state, a.run, a.photos, a.error, alarm?.state]); if (sig === this.sig) return; this.sig = sig;
    if (this.config.page) this.$('h2').textContent = 'Watchdog and photos';
    this.$('.top p').textContent = this.config.page && !busy && s.state !== 'failed' ? 'It goes to your spots by itself and takes photos.' : [LABEL[s.state] || s.state, busy && a.last_area, busy && a.photos && many(a.photos), s.state === 'failed' && a.error].filter(Boolean).join(' · ');
    const tag = this.$('.tag'); tag.hidden = !alarm; tag.textContent = alarm ? ALARM[alarm.state] || alarm.state : ''; tag.classList.toggle('hot', ['triggered', 'pending'].includes(alarm?.state) || !!a.person && busy);
    this.$('.go').replaceChildren(...busy ? [this.btn('Stop and go home', { do: 'stop' }, 'end')] : [this.btn('Start watchdog', { do: 'start' }, 'main'), this.btn('Quick look', { do: 'quick_look' }), this.btn('Find pet', { do: 'find_pet' })]);
    this.$('.arm').hidden = !own;
    if (own) this.$('.arm').replaceChildren(...alarm.state === 'disarmed' ? [this.btn('Arm away', { do: 'arm_away' }), this.btn('Arm home', { do: 'arm_home' })] : [this.btn('Disarm', { do: 'disarm' })]);
    this.$('[data-do=page]').hidden = !!this.config.page || !this._hass.user?.is_admin || !this._hass.panels?.['auto-matic'];
    this.alarm = a.alarm; this.fetch();
  }

  btn(text, data, cls = '') { const b = el('button', { textContent: text, className: cls, type: 'button' }); Object.assign(b.dataset, data); return b; }
  fail(e) { const p = this.$('.err'); p.hidden = false; p.textContent = e?.message || e?.body?.message || 'That did not work'; clearTimeout(this.failT); this.failT = setTimeout(() => { p.hidden = true; }, 8000); }

  async fetch() {
    try { this.runs = await this._hass.callWS({ type: 'auto_matic/runs' }); } catch (e) { return this.fail(e); }
    if (this.open) return;
    this.$('.runs').replaceChildren(...this.runs.length ? this.runs.map(r => this.section(r)) : [el('p', { className: 'meta', textContent: 'No photos yet. Press Quick look to see every area once.' })]);
  }

  /* one tile per area: the photo with a person, else the newest */
  section(run) {
    const areas = new Map(); for (const p of run.photos) { const now = areas.get(p.stop); if (!now || !now.person && !now.pet) areas.set(p.stop, p); }
    const person = run.photos.some(p => p.person), moved = run.photos.some(p => p.moved), judged = run.judged === 'false_alarm' ? 'False alarm' : null;
    const when = new Date(run.started).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' });
    const play = this.btn('▶', { run: run.id, play: 1 }, 'play'); play.setAttribute('aria-label', `Play ${run.what}`);
    return el('section', { className: 'run' },
      el('header', {}, el('div', {}, el('h3', { textContent: run.what }), el('p', { className: 'meta', textContent: `${when} · ${many(run.photos.length)}` })),
        person || moved || judged ? el('span', { className: 'tag' + (person && !judged ? ' hot' : ''), textContent: judged || (person ? 'Person' : 'Changed') }) : null, play),
      el('div', { className: 'grid' }, ...[...areas.values()].map(p => {
        const img = el('img', { alt: '', loading: 'lazy' }); this.link(run, p, 'thumb').then(u => { img.src = u; }, () => {});
        const tile = el('button', { className: 'tile' + (p.person ? ' person' : ''), type: 'button' }, img, el('b', { textContent: p.stop }), p.person || p.pet || p.moved ? el('i', { textContent: p.person ? 'Person' : p.pet ? 'Pet' : 'Changed' }) : null);
        Object.assign(tile.dataset, { run: run.id, file: p.file }); return tile;
      })));
  }

  /* a short signed link per photo: the picture itself needs a login */
  link(run, photo, size) {
    const path = `/api/auto_matic/photo/${run.id}/${size}/${photo.file}`, old = this.links.get(path); if (old && Date.now() - old.at < 240000) return old.url;
    const url = this._hass.callWS({ type: 'auth/sign_path', path, expires: 300 }).then(r => this._hass.hassUrl ? this._hass.hassUrl(r.path) : r.path);
    url.catch(() => this.links.delete(path)); this.links.set(path, { at: Date.now(), url }); return url;
  }

  caption(p) {
    const l = this.open.photos, i = l.indexOf(p); this.at = p; this.$('.cap b').textContent = p.stop + (p.person ? ' · Person' : p.pet ? ' · Pet' : p.moved ? ' · Changed' : '');
    this.$('.cap span').textContent = `${new Date(p.at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', second: '2-digit' })} · ${i + 1} of ${l.length}`;
    this.$('.note').textContent = p.note || ''; const s = this.$('input'); s.max = l.length - 1; s.value = i;
  }
  knob() { this.$('[data-do=play]').textContent = this.film.on ? 'Pause' : 'Play'; }

  show(run, file, play) {
    this.open = run; this.$('.home').hidden = true; this.$('.view').hidden = false; this.$('.judge').hidden = !!run.judged || !run.photos.some(p => p.person || p.moved);
    const p = run.photos.find(x => x.file === file) || run.photos[0]; if (play && !calm()) this.film.play(run.photos, p); else this.film.still(p).catch(e => this.fail(e)); this.knob();
  }

  async press(d) {
    const step = n => { const l = this.open.photos; this.film.still(l[(l.indexOf(this.at) + n + l.length) % l.length]); this.knob(); };
    if (d.run) return this.show(this.runs.find(r => r.id === d.run), d.file, d.play);
    try {
      switch (d.do) {
        case 'page': history.pushState(null, '', '/auto-matic'); return window.dispatchEvent(new CustomEvent('location-changed', { detail: { replace: false } }));
        case 'back': this.film.stop(); this.open = null; this.$('.home').hidden = false; this.$('.view').hidden = true; return this.fetch();
        case 'prev': return step(-1);
        case 'next': return step(1);
        case 'play': if (this.film.on) this.film.still(this.at); else this.film.play(this.open.photos, this.at); return this.knob();
        case 'real': case 'false': await this._hass.callService('auto_matic', 'judge', { run: this.open.id, real: d.do === 'real' }); this.$('.judge').hidden = true; return;
        case 'arm_away': case 'arm_home': return await this._hass.callService('alarm_control_panel', 'alarm_' + d.do, { entity_id: this.alarm });
        case 'disarm': // a code is typed in Home Assistant's own window
          if (this._hass.states[this.alarm].attributes.code_format) return this.dispatchEvent(new CustomEvent('hass-more-info', { bubbles: true, composed: true, detail: { entityId: this.alarm } }));
          return await this._hass.callService('alarm_control_panel', 'alarm_disarm', { entity_id: this.alarm });
        default: await this._hass.callService('auto_matic', d.do, {});
      }
    } catch (e) { this.fail(e); }
  }
}
/* Home Assistant replaces the element registry while it starts; a card that was faster than that is forgotten, so look again */
const register = () => customElements.get('auto-matic-card') || customElements.define('auto-matic-card', class extends AutoMaticCard {});
register(); [200, 800, 2000, 5000].forEach(ms => setTimeout(register, ms));
window.customCards = window.customCards || [];
window.customCards.push({ type: 'auto-matic-card', name: 'AutoMatic', description: 'Your Matic robot on watch: start, stop and photos' });
