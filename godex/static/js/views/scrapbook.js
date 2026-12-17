// Scrapbook: GO Stamp Rallies, apart from the Pokédex like the game's own Scrapbook. Each rally lists its stamps
// (PokéStops) with coordinates to copy; you mark the ones you collected yourself or got as a gift. Only stamps you
// collected yourself count towards a rally's rewards, as in the game.
import { h, icon, fmt, toast, copyText, modal } from '../dom.js';
import { bgUrl } from '../components.js';
import { norm } from '../model.js';

const st = { data: null, loading: null, show: 'all', text: '', open: null };
const SHOW = [['all', 'All'], ['going', 'In progress'], ['done', 'Complete'], ['none', 'Not started']];
const today = () => new Date().toISOString().slice(0, 10);
const DATE = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
const day = iso => DATE.format(new Date(`${iso}T12:00:00`));

async function fetchData(app) {
  const res = await fetch(`${app.cfg.base}/api/${app.admin ? 'admin/' : ''}scrapbook`, { credentials: 'same-origin' });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const d = await res.json();
  d.mine = new Map(d.stamps.map(s => [`${s.rally_id}|${s.stamp_id}`, s]));
  d.claimed = new Set(d.rewards.map(r => `${r.rally_id}|${r.reward_id}`));
  return d;
}

/** Counts for a rally or one of its groups. */
function tally(d, rally, groups = rally.groups) {
  let n = 0, self = 0, gift = 0, ready = 0, rewards = 0;
  for (const g of groups) {
    let gs = 0;
    for (const s of g.stamps) {
      n++;
      const m = d.mine.get(`${rally.id}|${s.id}`);
      if (m?.how === 'self') { self++; gs++; } else if (m?.how === 'gift') gift++;
    }
    if (rally.rule === 'pairs') { ready += Math.floor(gs / 2); rewards += Math.floor(g.stamps.length / 2); }
  }
  if (rally.rule === 'each') { ready = self; rewards = n; }
  if (rally.rule === 'all') { ready = self === n ? 1 : 0; rewards = 1; }
  const claimed = [...d.claimed].filter(k => k.startsWith(`${rally.id}|`)
    && (groups === rally.groups || groups.some(g => k.startsWith(`${rally.id}|${g.name}#`)))).length;
  return { n, self, gift, have: self + gift, ready, rewards, claimed };
}

function when(r) {
  if (r.schedule_unknown) return { text: r.archived ? 'Ended · date unverified' : 'Dates not verified', cls: r.archived ? 'ended' : 'soon' };
  const t = today();
  if (r.ends && r.ends < t) return { text: `Ended ${day(r.ends)}`, cls: 'ended' };
  if (r.starts && r.starts > t) return { text: `Starts ${day(r.starts)}`, cls: 'soon' };
  return { text: r.ends ? `Until ${day(r.ends)}` : 'No end date', cls: 'live' };
}

/** The reward background to show for a rally: its own, else the first group's or stamp's. */
function art(app, r) {
  const id = r.background || r.groups.find(g => g.background)?.background
    || r.groups.flatMap(g => g.stamps).find(s => s.background)?.background;
  return id ? app.model.backgrounds.get(id) : null;
}

export function render(main, app, { update = false } = {}) {
  if (!st.data || !update) {
    if (!st.data) main.replaceChildren(h('section', { class: 'view' }, h('p', { class: 'muted', text: 'Loading the Scrapbook…' })));
    st.loading = fetchData(app).then(d => {
      st.data = d;
      if (main.dataset.view === 'scrapbook') paint(main, app);
      st.open?.repaint();
    }).catch(() => {
      main.replaceChildren(h('div', { class: 'empty big' }, h('p', { text: 'The Scrapbook could not be loaded.' }),
        h('button', { class: 'btn', type: 'button', onclick: () => render(main, app) }, 'Try again')));
    });
    if (!st.data) return;
  }
  paint(main, app);
}

function paint(main, app) {
  const d = st.data;
  const all = d.rallies;
  const totals = all.reduce((t, r) => { const x = tally(d, r); t.n += x.n; t.self += x.self; t.gift += x.gift; return t; }, { n: 0, self: 0, gift: 0 });
  const grid = h('div', { class: 'rallygrid', role: 'list' });
  const count = h('p', { class: 'resultbar-t' });
  const list = () => {
    const text = norm(st.text);
    const shown = all.filter(r => {
      const x = tally(d, r);
      const state = x.have === 0 ? 'none' : x.have === x.n && !r.catalogue_incomplete ? 'done' : 'going';
      return (st.show === 'all' || st.show === state)
        && (!text || norm(`${r.name} ${r.place} ${r.groups.map(g => g.name).join(' ')}`).includes(text));
    });
    count.replaceChildren(h('b', { text: fmt(shown.length) }), ` rall${shown.length === 1 ? 'y' : 'ies'}`);
    grid.replaceChildren(...(shown.length ? shown.map(r => card(app, r))
      : [h('p', { class: 'empty', text: 'No stamp rally matches that.' })]));
  };
  const seg = h('div', { class: 'seg sm', role: 'group' }, SHOW.map(([v, label]) => h('button', {
    type: 'button', class: st.show === v ? 'on' : '', 'aria-pressed': String(st.show === v),
    onclick: e => { st.show = v; for (const b of e.currentTarget.parentNode.children) b.classList.toggle('on', b === e.currentTarget); list(); },
  }, label)));
  main.replaceChildren(h('section', { class: 'view scrapview' },
    h('header', { class: 'view-head' },
      h('a', { class: 'backlink', href: app.root('/'), 'data-nav': '1' }, icon('left'), 'Pokédex'),
      h('h1', { text: 'Scrapbook' }),
      h('p', { class: 'muted' }, `GO Stamp Rallies: ${fmt(totals.self + totals.gift)} of ${fmt(totals.n)} stamps`,
        totals.gift ? ` (${fmt(totals.gift)} gifted)` : '', '. Tap a rally for its stamps and their coordinates.')),
    h('div', { class: 'bgbar' },
      h('label', { class: 'bgfind' }, h('span', { class: 'sr', text: 'Find a rally' }),
        h('input', { type: 'search', placeholder: 'Find: tokyo, poké lid, hokkaido ...', value: st.text, autocomplete: 'off',
          oninput: e => { st.text = e.target.value; list(); } })),
      seg),
    app.admin && d.unresolved_stamps?.length ? h('p', { class: 'stamp-conflict small' },
      `${d.unresolved_stamps.length} older stamp record(s) need a location. They are preserved and excluded from totals.`,
      h('button', { class: 'btn sm', type: 'button', onclick: () => openRally(app, all.find(r => r.id === d.unresolved_stamps[0].rally_id)) }, 'Review stamp locations')) : null,
    count, grid,
    h('p', { class: 'muted small' }, 'Stamps you collected yourself count towards rewards; gifted ones fill the page but not the reward track. ',
      `Rally list updated ${d.updated ? day(d.updated) : ''}.`)));
  list();
}

function card(app, r) {
  const x = tally(st.data, r);
  const w = when(r);
  const bg = art(app, r);
  const url = stampImage(app, r.image) || bgUrl(app, bg);
  return h('button', { type: 'button', class: ['rallycard', x.have === x.n && !r.catalogue_incomplete && 'done', w.cls], role: 'listitem', onclick: () => openRally(app, r),
    'aria-label': `${r.name}: ${x.have} of ${x.n} stamps` },
  h('span', { class: ['rally-art', r.image && 'stamp-cover', !url && 'noart'] }, graphic(url),
    h('span', { class: ['rally-when', w.cls], text: w.text })),
  h('span', { class: 'rally-nm', text: r.name }),
  h('span', { class: 'rally-place', text: r.place }),
  bar(x),
  h('span', { class: 'rally-meta' }, h('b', { text: `${fmt(x.have)}/${fmt(x.n)}` }), ' stamps',
    r.rule === 'unknown' ? '' : x.rewards > 1 || r.rule !== 'all' ? ` · ${fmt(x.ready)}/${fmt(x.rewards)} rewards` : x.ready ? ' · reward ready' : ''));
}

function bar(x) {
  const pct = v => `${x.n ? (100 * v / x.n).toFixed(2) : 0}%`;
  return h('span', { class: 'rally-bar', role: 'presentation' },
    h('span', { class: 'self', style: { width: pct(x.self) } }), h('span', { class: 'gift', style: { width: pct(x.gift) } }));
}

// ------------------------------------------------------------------ one rally

function openRally(app, r) {
  const body = h('div', { class: 'dlg-body rallydetail' });
  const dlg = modal(r.name, body, { wide: true, onClose: () => { st.open = null; } });
  const open = new Set(r.groups.length === 1 ? [r.groups[0].name] : []);
  st.open = { repaint: () => paintRally(app, r, body, open) };
  paintRally(app, r, body, open);
  return dlg;
}

/** Local artwork only: keep the site's CSP and offline deployment behavior. */
function stampImage(app, file) {
  if (!file || !/^[A-Za-z0-9_./ ()-]+\.(png|webp)$/.test(file) || file.split('/').some(p => p === '..' || !p)) return null;
  return `${app.cfg.base}/media/sprites/stamps/${file.split('/').map(encodeURIComponent).join('/')}`;
}

function graphic(url, cls = '', title = '') {
  return h('span', { class: ['stamp-graphic', cls], title },
    icon('stamp'),
    url ? h('img', { src: url, alt: '', loading: 'lazy', decoding: 'async', draggable: 'false',
      onerror: e => { e.currentTarget.remove(); } }) : null);
}

const coord = s => `${s.lat},${s.lng}`;
const mapUrl = s => `https://www.google.com/maps/search/?api=1&query=${s.lat},${s.lng}`;

async function copyCoords(stamps, label) {
  const withCoords = stamps.filter(s => s.lat != null);
  if (!withCoords.length) { toast('Nothing left to copy'); return; }
  const text = withCoords.map(coord).join('\n');
  toast((await copyText(text)) ? `${label}: ${withCoords.length} copied` : 'Could not copy');
}

function paintRally(app, r, body, open) {
  const d = st.data;
  const x = tally(d, r);
  const w = when(r);
  const scroll = body.closest('.dlg-in')?.scrollTop || 0;
  const stamps = r.groups.flatMap(g => g.stamps);
  const missing = stamps.filter(s => d.mine.get(`${r.id}|${s.id}`)?.how !== 'self');
  const head = h('div', { class: 'rally-head' },
    h('p', { class: 'rally-reward', text: r.reward }),
    r.catalogue_incomplete ? h('p', { class: 'muted small', text: 'This rally lists the stamps identified so far. More locations may be missing.' }) : null,
    r.source_note ? h('p', { class: 'muted small', text: r.source_note }) : null,
    h('p', { class: 'muted small' }, `${r.place} · ${w.text}`,
      r.source ? [' · ', h('a', { href: r.source, target: '_blank', rel: 'noopener noreferrer', text: 'Source' })] : null),
    bar(x),
    h('p', { class: 'rally-meta' }, h('b', { text: `${fmt(x.have)} of ${fmt(x.n)}` }), ' stamps',
      x.gift ? ` (${fmt(x.gift)} gifted)` : '', r.rule === 'unknown' ? '' : ` · rewards ${fmt(x.ready)} of ${fmt(x.rewards)} ready, ${fmt(x.claimed)} claimed`),
    h('div', { class: 'dlg-actions start' },
      h('button', { class: 'btn sm', type: 'button', onclick: () => copyCoords(missing, 'Coordinates of the stamps still to collect') },
        icon('copy'), `Copy route (${fmt(missing.filter(s => s.lat != null).length)})`),
      h('button', { class: 'btn sm', type: 'button', onclick: () => copyCoords(stamps, 'All coordinates') }, icon('copy'), 'Copy all'),
      r.rule === 'all' ? rewardToggle(app, r, '', x.ready > 0) : null));
  const groups = r.groups.map(g => group(app, r, g, open));
  body.replaceChildren(head, ...unresolved(app, r), ...groups);
  const scroller = body.closest('.dlg-in');
  if (scroller) scroller.scrollTop = scroll;
}

function group(app, r, g, open) {
  const d = st.data;
  const gx = tally(d, r, [g]);
  const rows = h('ul', { class: 'stamps' }, g.stamps.map(s => stampRow(app, r, s)));
  if (r.groups.length === 1) return rows;
  const bg = g.background ? app.model.backgrounds.get(g.background) : null;
  const url = bgUrl(app, bg);
  const det = h('details', { class: 'stampgroup', open: open.has(g.name),
    ontoggle: e => { if (e.currentTarget.open) open.add(g.name); else open.delete(g.name); } },
  h('summary', {},
    url ? h('img', { class: 'grp-art', src: url, alt: '', loading: 'lazy' }) : h('span', { class: 'grp-art' }),
    h('span', { class: 'grp-nm', text: g.name }),
    h('span', { class: 'grp-meta' }, `${fmt(gx.have)}/${fmt(gx.n)}`,
      r.rule === 'pairs' ? ` · ${fmt(gx.ready)} reward${gx.ready === 1 ? '' : 's'} ready` : '')),
  h('div', { class: 'grp-tools' },
    h('button', { class: 'btn sm', type: 'button', onclick: () => copyCoords(g.stamps.filter(s => d.mine.get(`${r.id}|${s.id}`)?.how !== 'self'), `${g.name}: stamps still to collect`) },
      icon('copy'), 'Copy route'),
    app.admin && gx.self < gx.n ? h('button', { class: 'btn sm', type: 'button',
      onclick: () => save(app, r, { stamp_ids: g.stamps.filter(s => d.mine.get(`${r.id}|${s.id}`)?.how !== 'self').map(s => s.id), how: 'self', got_on: today() }, `${g.name}: all collected`) },
    icon('check'), 'Mark all collected') : null,
    r.rule === 'pairs' ? pairClaims(app, r, g, gx) : null),
  rows);
  return det;
}

function stampRow(app, r, s) {
  const m = st.data.mine.get(`${r.id}|${s.id}`);
  const how = m?.how || null;
  const label = { self: 'Collected', gift: 'Gift', null: 'Not yet' }[how];
  const next = { null: 'self', self: 'gift', gift: null }[how];
  const state = app.admin
    ? h('button', { class: ['stampstate', how || 'none'], type: 'button', title: `${label}: tap for ${{ self: 'collected yourself', gift: 'a gift', null: 'not yet' }[next]}`,
      'aria-label': `${s.name}: ${label}. Change`, onclick: () => save(app, r, { stamp_ids: [s.id], how: next, got_on: next ? today() : null }, `${s.name}: ${next ? { self: 'collected', gift: 'gift' }[next] : 'not yet'}`) },
    how === 'self' ? icon('check') : how === 'gift' ? icon('wish') : null)
    : h('span', { class: ['stampstate', how || 'none'], title: label, 'aria-label': label },
      how === 'self' ? icon('check') : how === 'gift' ? icon('wish') : null);
  const bg = s.background ? app.model.backgrounds.get(s.background) : null;
  return h('li', { class: ['stamp', how || 'none'] },
    state,
    graphic(stampImage(app, s.image || r.image), 'stamp-thumb', s.image ? (s.image_note || 'Stamp artwork') : 'Rally illustration; exact stamp artwork not yet mapped'),
    h('div', { class: 'stamp-b' },
      h('b', { text: s.name }),
      h('span', { class: 'muted small' }, [s.place, s.note, m?.got_on && `${how === 'gift' ? 'gift' : 'got'} ${day(m.got_on)}`,
        how === 'gift' && m.friend ? `from ${m.friend}` : null].filter(Boolean).join(' · ')),
      app.admin && how === 'gift' ? h('input', { class: 'giftfrom', value: m.friend || '', placeholder: 'Gift from (only you see this)', maxlength: 40,
        onchange: e => save(app, r, { stamp_ids: [s.id], how: 'gift', friend: e.target.value.trim(), got_on: m.got_on }, 'Saved') }) : null,
      r.rule === 'each' && how === 'self' ? rewardToggle(app, r, s.id, true, bg) : null),
    s.lat != null ? h('button', { class: 'coord', type: 'button', title: 'Copy coordinates',
      onclick: async () => toast((await copyText(coord(s))) ? `Copied ${coord(s)}` : 'Could not copy') },
    h('span', { text: `${(+s.lat).toFixed(4)}, ${(+s.lng).toFixed(4)}` }), icon('copy')) : null,
    s.lat != null ? h('a', { class: 'iconbtn sm', href: mapUrl(s), target: '_blank', rel: 'noopener noreferrer', title: 'Open in Maps', 'aria-label': `${s.name} on a map` }, icon('link')) : null);
}

function rewardToggle(app, r, rewardId, ready, bg = null) {
  const claimed = st.data.claimed.has(`${r.id}|${rewardId}`);
  const thumb = bgUrl(app, bg);
  if (!app.admin) return claimed ? h('span', { class: 'chip on' }, icon('check'), 'Reward claimed') : ready ? h('span', { class: 'chip' }, 'Reward ready') : null;
  return h('label', { class: ['rewardtoggle', !ready && 'notready'] },
    h('input', { type: 'checkbox', checked: claimed, disabled: !ready && !claimed,
      onchange: e => saveReward(app, r, rewardId, e.target.checked) }),
    thumb ? h('img', { src: thumb, alt: '', loading: 'lazy' }) : null,
    h('span', { text: claimed ? 'Reward claimed' : ready ? 'Reward ready: claimed?' : 'Reward: collect every stamp yourself first' }));
}

function pairClaims(app, r, g, gx) {
  const ids = Array.from({ length: Math.floor(g.stamps.length / 2) }, (_, i) => `${g.name}#${i + 1}`);
  const claimed = ids.filter(id => st.data.claimed.has(`${r.id}|${id}`)).length;
  const text = `${fmt(claimed)} of ${fmt(gx.ready)} claimed`;
  if (!app.admin) return h('span', { class: 'muted small', text });
  return h('span', { class: 'pairclaims' },
    h('button', { class: 'iconbtn sm', type: 'button', 'aria-label': 'One fewer claimed', disabled: claimed === 0,
      onclick: () => saveReward(app, r, ids[claimed - 1], false) }, icon('minus')),
    h('span', { class: 'small', text }),
    h('button', { class: 'iconbtn sm', type: 'button', 'aria-label': 'One more claimed', disabled: claimed >= gx.ready,
      onclick: () => saveReward(app, r, ids[claimed], true) }, icon('plus')));
}

/** Old town-only IDs could mean more than one prefecture. Never guess their owner. */
function unresolved(app, r) {
  if (!app.admin) return [];
  return (st.data.unresolved_stamps || []).filter(s => s.rally_id === r.id).map(s => {
    const selected = new Set();
    const action = h('button', { class: 'btn sm', type: 'button', disabled: true }, 'Assign selected locations');
    action.addEventListener('click', async () => {
      action.disabled = true;
      try {
        const result = await app.post('resolve-stamp', { rally_id: r.id, stamp_id: s.stamp_id, stamp_ids: [...selected] });
        await after(app, result, 'Stamp location resolved');
      } catch { action.disabled = selected.size === 0; }
    });
    return h('section', { class: 'stamp-conflict' },
      h('h3', { text: `Choose the location for ${s.candidates[0]?.name || s.stamp_id}` }),
      h('p', { class: 'small muted', text: 'An older record used the same name for different places. Your record is preserved, but does not count until you choose its location.' }),
      h('p', { class: 'small', text: [s.how === 'gift' ? 'Gift' : 'Collected', s.got_on && day(s.got_on), s.friend && `from ${s.friend}`].filter(Boolean).join(' · ') }),
      ...s.candidates.map(c => h('label', { class: 'rewardtoggle' },
        h('input', { type: 'checkbox', onchange: e => { if (e.target.checked) selected.add(c.id); else selected.delete(c.id); action.disabled = selected.size === 0; } }),
        `${c.name} — ${c.group}`)), action);
  });
}

// ------------------------------------------------------------------ saving

async function after(app, data, message) {
  st.data = await fetchData(app);
  st.open?.repaint();
  const main = document.getElementById('main');
  if (main.dataset.view === 'scrapbook') paint(main, app);
  toast(message, { label: 'Undo', run: async () => {
    try {
      const u = await app.post('undo', { batch: data.batch });
      st.data = await fetchData(app);
      st.open?.repaint();
      if (main.dataset.view === 'scrapbook') paint(main, app);
      toast(`Undone: ${u.undone.summary}`);
    } catch { /* toast already shown */ }
  } });
}

async function save(app, r, fields, message) {
  try { await after(app, await app.post('stamps', { rally_id: r.id, ...fields }), message); } catch { /* toast already shown */ }
}

async function saveReward(app, r, rewardId, claimed) {
  try {
    await after(app, await app.post('rally-reward', { rally_id: r.id, reward_id: rewardId, claimed, claimed_on: claimed ? today() : null }),
      claimed ? 'Reward claimed' : 'Reward not claimed');
  } catch { /* toast already shown */ }
}
