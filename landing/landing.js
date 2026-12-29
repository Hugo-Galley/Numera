// Landing de Numera. Pas de dépendance ni de build : ce fichier est servi tel quel.
// index.html porte les repères : data-t (texte), data-b (attributs), data-on (évènements),
// data-if (affichage), data-ref (élément) et <template data-for> (listes). `renderVals()` fournit les valeurs.
'use strict';

const lire = (scope, path) => path.split('.').reduce((o, k) => (o == null ? undefined : o[k]), scope);

class Vue {
  state = {};
  setState(p) {
    this.avant = this.avant || { ...this.state };
    this.state = { ...this.state, ...p };
    if (this.prevu) return;
    this.prevu = true;
    queueMicrotask(() => {
      this.prevu = false;
      const avant = this.avant; this.avant = null;
      this.rendre();
      if (this.componentDidUpdate) this.componentDidUpdate(null, avant);
    });
  }
  monter(racine) {
    this.racine = racine;
    racine.querySelectorAll('[data-item]').forEach((n) => n.remove());
    this.rendre();
    if (this.componentDidMount) this.componentDidMount();
  }
  rendre() { this.appliquer(this.racine, this.renderVals()); }
  appliquer(n, scope) {
    if (n.tagName === 'TEMPLATE') return this.liste(n, scope);
    n.portee = scope;
    const d = n.dataset;
    if (!n.pret) {
      n.pret = true;
      if (d.ref) this.els[d.ref].current = n;
      if (d.b) n.liens = JSON.parse(d.b);
      if (d.on) d.on.split(' ').forEach((x) => { const [ev, path] = x.split(':'); n.addEventListener(ev, (e) => { const f = lire(n.portee, path); if (f) f(e); }); });
    }
    if (n.liens) for (const [nom, modele] of n.liens) {
      const v = modele.replace(/\{\{([\w.]+)\}\}/g, (_, p) => lire(scope, p));
      if (n.getAttribute(nom) !== v) n.setAttribute(nom, v);
    }
    if (d.if) n.style.display = lire(scope, d.if) ? 'block' : 'none';
    if (d.t) { const v = String(lire(scope, d.t) ?? ''); if (n.textContent !== v) n.textContent = v; return; }
    for (let c = n.firstElementChild; c; c = c.nextElementSibling) if (!('item' in c.dataset)) this.appliquer(c, scope);
  }
  liste(t, scope) {
    const vals = lire(scope, t.dataset.for) || [];
    t.noeuds = t.noeuds || [];
    while (t.noeuds.length > vals.length) t.noeuds.pop().remove();
    vals.forEach((v, i) => {
      if (!t.noeuds[i]) {
        const n = t.content.firstElementChild.cloneNode(true);
        n.dataset.item = '';
        (t.noeuds[i - 1] || t).after(n);
        t.noeuds[i] = n;
      }
      this.appliquer(t.noeuds[i], { ...scope, [t.dataset.as]: v });
    });
  }
}

const INK = '#0F172A', DISP = '"Special Gothic Expanded One", "Arial Black", sans-serif';
const NB = '\u00a0';
const eur = (n, d = 2) => n.toFixed(d).replace('.', ',').replace(/\B(?=(\d{3})+(?!\d))/g, NB) + NB + '€';
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const still = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const tactile = () => window.matchMedia('(hover: none)').matches;

/* Le mois d'exemple, dans l'ordre d'arrivée (à droite). `left` : place dans le salaire, `z` : ordre d'empilement. */
const FLOWS = [
  { id: 'logement', name: 'Logement', v: 890, left: 2, z: 0, c: '#2B3FE0', d: '#131C6E', l: '#8FA0FF', lines: [['Foncia, loyer', 890]] },
  { id: 'transport', name: 'Transport', v: 180, left: 5, z: 5, c: '#5DB7FF', d: '#1D5FB8', l: '#D6EEFF', lines: [['Navigo', 86.4], ['SNCF Connect', 58.6], ['TotalEnergies', 35]] },
  { id: 'factures', name: 'Factures', v: 236, left: 6, z: 4, c: '#FFC22E', d: '#DE6A10', l: '#FFF0B8', lines: [['EDF', 96], ['Eau', 44.01], ['Basic-Fit', 29.99], ['MAIF', 21.4], ['Free Mobile', 19.99], ['Netflix', 13.49], ['Spotify', 11.12]] },
  { id: 'nourriture', name: 'Nourriture', v: 610, left: 0, z: 1, c: '#FF5A2C', d: '#A31D22', l: '#FFB08A', lines: [['Intermarché', 241.8], ['Carrefour', 163.45], ['Monoprix', 106.55], ['Biocoop', 98.2]] },
  { id: 'sorties', name: 'Sorties', v: 197, left: 3, z: 6, c: '#FF86B8', d: '#C22A6C', l: '#FFDCEA', lines: [['Big Mamma', 62.5], ['Le Comptoir du Marché', 62.2], ['Uber Eats', 48.3], ['UGC Ciné Cité', 24]] },
  { id: 'investi', name: 'Investi', v: 300, left: 4, z: 3, c: '#7A45E6', d: '#331479', l: '#C6ABFF', lines: [['Amundi MSCI World', 200], ['Assurance-vie', 100]] },
  { id: 'epargne', name: 'Épargne', v: 409, left: 1, z: 2, c: '#0FA36B', d: '#07503A', l: '#8DEBC2', lines: [['Livret A', 300], ['Reste sur le compte', 109]] }
];
/* Le diagramme prend la hauteur disponible : tout est recalculé à partir d'elle. */
const PLEIN = 0.85;
let FH = 0;
const poserFlux = (H) => {
  if (H === FH) return;
  FH = H;
  const k = (H * PLEIN) / 2822, gap = (H * (1 - PLEIN)) / 6;
  let y = 0;
  FLOWS.forEach((f) => { f.h = f.v * k; f.yr = y; y += f.h + gap; });
  y = (H * (1 - PLEIN)) / 2;
  FLOWS.slice().sort((a, b) => a.left - b.left).forEach((f) => { f.yl = y; y += f.h; });
};
poserFlux(400);
const flowY = (f, u) => {
  const t = clamp((u - 0.15) / 0.47, 0, 1), e = t * t * t * (t * (t * 6 - 15) + 10);
  return f.yl + (f.yr - f.yl) * e;
};

const SHOTS = ['Bilan du mois', 'Marchands', 'Échéances', 'Épargne', 'Investissements', 'Choses à régler'];

/* Composition réelle des deux ETF de la démo : 3 caractères de poids, 1 de pays, 1 de secteur + fonds. */
const ETF = window.NUMERA_ETF; // etf.js
const COUNTRY = { USA: 'États-Unis', TWN: 'Taïwan', JPN: 'Japon', KOR: 'Corée du Sud', CHN: 'Chine', GBR: 'Royaume-Uni', CAN: 'Canada', IND: 'Inde', DEU: 'Allemagne', CHE: 'Suisse', FRA: 'France', AUS: 'Australie', NLD: 'Pays-Bas' };
const CC = ['#2B3FE0', '#FF5A2C', '#FF86B8', '#5DB7FF', '#FFC22E', '#7A45E6', '#0FA36B', '#FF9A4D', '#C6ABFF', '#F4F5F2', '#7DE0B5', '#FFDCEA', '#FFD98A', '#64748B'];
const SC = ['#2B3FE0', '#0FA36B', '#FF9A4D', '#FF86B8', '#5DB7FF', '#7A45E6', '#FFC22E', '#FF5A2C', '#C6ABFF', '#7DE0B5', '#F4F5F2'];
const RAMP = ['#FF5A2C', '#FF86B8', '#7A45E6', '#2B3FE0', '#22329F'];
const MODES = [
  ['Vos 2 ETF', "10 000 € placés, deux lignes sur votre relevé : un ETF Monde et un ETF Émergents. C'est à peu près tout ce que votre banque vous en dit."],
  ['Par entreprise', "En vrai, vous possédez un bout de plus de 1 900 entreprises. 462 € chez Apple, 315 € chez Nvidia, et quelques centimes chez beaucoup d'autres."],
  ['Par pays', "Un ETF « Monde », c'est d'abord les États-Unis : 5 806 € sur 10 000. La France en reçoit 185."],
  ['Par secteur', "3 033 € sont dans la tech, presque un tiers. Vous pensiez avoir misé sur toute l'économie."]
];

const SUBS = [
  { n: 'Basic-Fit', p: 29.99, c: '#FF5A2C', d: '#8E1B1B', t: INK },
  { n: 'Free Mobile', p: 19.99, c: '#F4F5F2', d: '#97A1B3', t: INK },
  { n: 'Netflix', p: 13.49, c: '#2B3FE0', d: '#0F1650', t: '#FFFFFF' },
  { n: 'Spotify', p: 11.12, c: '#0FA36B', d: '#06402E', t: '#FFFFFF' }
];
const MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];

const ROWS = [
  ['VIR SEPA RECU ACME CONSEIL SAL 11/26', '+2822,20', 'Salaire', '+2 822,20 €', 'Télétravail et tickets resto pris en compte.', '#0FA36B'],
  ['PRLV SEPA FREE MOBILE 06XXXXXX12', '-19,99', 'Free Mobile', '−19,99 €', 'Abonnement. Le prochain passe le 8 décembre.', '#7A45E6'],
  ['CB CARREFOUR 1234 PARIS 14/11', '-54,20', 'Carrefour', '−54,20 €', 'Rangé dans Nourriture, comme la dernière fois.', '#FF5A2C'],
  ['VIR INST VERS LIVRET A 0004417', '-500,00', 'Vers votre Livret A', '500,00 €', "Ce n'est pas une dépense, c'est toujours votre argent.", '#5DB7FF', 1],
  ['PRLV EDF CLIENTS PARTICULIERS', '-96,00', 'EDF', '−96,00 €', "35 € de plus que le mois d'avant. Numera vous prévient.", '#FFC22E'],
  ['CB HOTEL BROOKLYN 210,00 USD', '-181,05', 'Hôtel à Brooklyn', '−181,05 €', 'Payé en dollars, converti au taux du jour.', '#FF86B8'],
  ['VIR INST M MARTIN JULIEN RESTO', '+23,50', 'Julien vous a remboursé', '+23,50 €', "Déduit du restaurant, pas compté comme un revenu.", '#0FA36B']
];

/* Ce que la banque envoie, et ce que Numera en fait : brut, montant brut, nom, montant, note, couleur. */
const SYNC = [
  ['VIR SEPA LOYER DUPONT IMMO', '-890,00', 'Loyer', '−890,00 €', "Vous l'aviez déjà noté. Une seule ligne.", '#2B3FE0'],
  ['PRLV NAVIGO ANNUEL IDF 0412', '-90,80', 'Navigo', '−90,80 €', 'Rangé dans Transport.', '#7A45E6'],
  ['CB MONOPRIX 4417 PARIS 11', '-31,40', 'Monoprix', '−31,40 €', 'Rangé dans Nourriture.', '#FF5A2C'],
  ['CB SNCF INTERNET', '-64,00', 'SNCF', '−64,00 €', 'Déjà noté ? Numera vous demande.', '#FFC22E']
];
const TALK = [
  { ask: "Combien j'ai mis dans les restos cet été ?", tool: 'get_expenses_by_category', panel: 'Dépenses, restaurants', rows: [['Juillet', 177.9], ['Août', 127.8], ['Septembre', 106.9]], c: '#FF5A2C', tl: 'De juillet à septembre', total: '412,60 €', a: "412,60 € entre juillet et septembre, soit 18 % de plus que le trimestre d'avant. Juillet pèse le plus lourd, avec 177,90 €." },
  { ask: 'Mes abonnements me coûtent combien par an ?', tool: 'get_subscriptions', panel: 'Abonnements', rows: SUBS.map((s) => [s.n, s.p]), c: '#FFC22E', tl: 'Sur douze mois', total: '895,08 €', a: '74,59 € par mois, donc 895,08 € par an. Basic-Fit en fait 40 % à lui tout seul.' },
  { ask: 'Si je perds mon boulot, je tiens combien de temps ?', tool: 'get_resilience', panel: 'Épargne', rows: [['Disponible tout de suite', 8868.4], ['Un mois de dépenses', 2163]], c: '#0FA36B', tl: 'Sans aucun revenu', total: '4,1 mois', a: 'Un peu plus de 4 mois. Vous avez 8 868,40 € disponibles tout de suite et vous dépensez en moyenne 2 163 € par mois.' },
  { ask: 'Range mes courses Carrefour dans Nourriture.', tool: 'update_transactions', fait: 'Rangé dans Numera', panel: 'Nourriture', rows: [['Avant', 412.3], ['Après', 610]], c: '#0FA36B', tl: '14 opérations rangées', total: '+197,70 €', a: "C'est fait, 14 achats Carrefour sont passés dans Nourriture. Si ça ne vous va pas, tout s'annule d'un clic dans Numera." }
];
const CMD = 'bash -c "$(curl -fsSL https://raw.githubusercontent.com/Hugo-Galley/numera/main/install.sh)"';

/* Grain : bruit légèrement flou puis égalisé, partagé par tous les dessins. */
let GRAIN = null;
function grain() {
  if (GRAIN) return GRAIN;
  const n = 512, a = new Float32Array(n * n), b = new Float32Array(n * n);
  let s = 12345;
  for (let i = 0; i < a.length; i++) { s = (s * 1664525 + 1013904223) >>> 0; a[i] = s / 4294967296; }
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const i = y * n + x, r = y * n + ((x + 1) & 511), d = ((y + 1) & 511) * n;
    b[i] = a[i] + 0.62 * a[r] + 0.62 * a[d + x] + 0.38 * a[d + ((x + 1) & 511)];
  }
  const hist = new Uint32Array(4096), out = new Float32Array(n * n);
  for (let i = 0; i < b.length; i++) hist[(b[i] / 2.63 * 4095) | 0]++;
  let c = 0; const cdf = new Float32Array(4096);
  for (let i = 0; i < 4096; i++) { c += hist[i]; cdf[i] = c / b.length; }
  for (let i = 0; i < b.length; i++) out[i] = cdf[(b[i] / 2.63 * 4095) | 0];
  return (GRAIN = out);
}
const canvasOf = (w, h) => { const c = document.createElement('canvas'); c.width = Math.max(1, w); c.height = Math.max(1, h); return c; };

function squarify(items, x, y, w, h, out) {
  let total = 0; for (const it of items) total += it.v;
  if (!total || w <= 0 || h <= 0) return;
  const k = (w * h) / total; let i = 0;
  while (i < items.length) {
    const side = Math.min(w, h); let sum = 0, j = i, best = Infinity;
    while (j < items.length) {
      const a = items[j].v * k, s = sum + a, big = items[i].v * k;
      const r = Math.max((side * side * big) / (s * s), (s * s) / (side * side * a));
      if (r > best) break;
      best = r; sum = s; j++;
    }
    const th = sum / side; let p = 0;
    for (; i < j; i++) {
      const len = (items[i].v * k) / th;
      if (w >= h) out(items[i], x, y + p, th, len); else out(items[i], x + p, y, len, th);
      p += len;
    }
    if (w >= h) { x += th; w -= th; } else { y += th; h -= th; }
  }
}

class Landing extends Vue {
  state = { flow: null, hover: null, mask: false, shot: 0, mode: 0, month: 12, off: {}, read: ROWS.length, sync: SYNC.length, talk: 0, ph: 4, typed: 99, words: 99, copied: '' };
  els = Object.fromEntries(['flowBox', 'flow', 'dots', 'etfBox', 'etf', 'tip', 'ballBox', 'ballTop', 'balls', 'st', 'bk', 'chat'].map((k) => [k, { current: null }]));
  timers = {}; rafs = {}; seen = {};

  componentDidMount() {
    this.dead = false;
    this.setupAll();
    const fonts = document.fonts;
    if (fonts && fonts.load) Promise.all([fonts.load('20px "Special Gothic Expanded One"'), fonts.load('600 20px "Special Gothic"')]).then(() => { if (!this.dead) { this.sprites = null; this.drawEtf(); this.drawBalls(); } }).catch(() => {});
    if (window.ResizeObserver) {
      const boites = { flowBox: ['fs', () => this.paintFlow()], etfBox: ['es', () => this.layoutEtf(true)], ballBox: ['bs', () => this.setupBalls()] };
      this.ro = new ResizeObserver(() => {
        clearTimeout(this.timers.rs);
        this.timers.rs = setTimeout(() => {
          if (!this.dead) for (const k in boites) { const n = this.els[k].current, o = this[boites[k][0]]; if (n && (!o || o.W !== n.clientWidth || o.H !== n.clientHeight)) boites[k][1](); }
        }, 120);
      });
      Object.keys(boites).forEach((k) => this.els[k].current && this.ro.observe(this.els[k].current));
    }
    if (still() || !window.IntersectionObserver) return;
    this.setState({ month: 0, read: 0, sync: 0, ph: 0, typed: 0, words: 0 });
    this.world = []; this.drawBalls();
    this.io = new IntersectionObserver((es) => es.forEach((e) => {
      const k = e.target.dataset.k;
      this.seen[k] = e.isIntersecting;
      if (!e.isIntersecting || this.seen[k + '!']) return;
      this.seen[k + '!'] = true;
      if (k === 'etf') this.timers.etf = setTimeout(() => this.setMode(1), 1100);
      if (k === 'balls') this.pour();
      if (k === 'st') this.timers.st0 = setTimeout(() => this.readAll(), 700);
      if (k === 'bk') this.timers.bk0 = setTimeout(() => this.syncStep(1), 600);
      if (k === 'chat') this.play(0);
    }), { threshold: 0.3 });
    [['etf', 'etfBox'], ['balls', 'ballBox'], ['st', 'st'], ['bk', 'bk'], ['chat', 'chat'], ['flow', 'flowBox']].forEach(([k, r]) => { const n = this.els[r].current; if (n) { n.dataset.k = k; this.io.observe(n); } });
    this.runDots();
  }
  componentWillUnmount() {
    this.dead = true;
    Object.values(this.timers).forEach(clearTimeout); Object.values(this.rafs).forEach(cancelAnimationFrame);
    this.ro && this.ro.disconnect(); this.io && this.io.disconnect();
  }
  setupAll() { this.paintFlow(); this.layoutEtf(true); this.setupBalls(); }
  size(box, cv, cap = 2) {
    const W = box.clientWidth || 1440, H = box.clientHeight || 600, S = clamp(window.devicePixelRatio || 1, 1, cap);
    const w = Math.round(W * S), h = Math.round(H * S);
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    return { W, H, S };
  }

  /* ---------- 1. Le salaire ---------- */
  paintFlow() {
    const cv = this.els.flow.current; if (!cv) return;
    const { W, S } = (this.fs = this.size(this.els.flowBox.current, cv, 1.5)); poserFlux(this.fs.H);
    this.size(this.els.flowBox.current, this.els.dots.current, 1.5);
    const N = grain(), pw = cv.width, g = 1.5 / S, mix = (p, b, t) => p.map((v, z) => Math.round(v + (b[z] - v) * t));
    this.layers = FLOWS.map((f, fi) => {
      const top = Math.min(f.yl, f.yr) - 4, bot = Math.max(f.yl, f.yr) + f.h + 30;
      const hh = Math.ceil((bot - top) * S), c = canvasOf(pw, hh), sh = canvasOf(pw, hh);
      const im = c.getContext('2d').createImageData(pw, hh), si = sh.getContext('2d').createImageData(pw, hh);
      const D = im.data, Q = si.data, base = rgb(f.c), dk = mix(rgb(f.d), base, 0.42), lt = mix(rgb(f.l), base, 0.5);
      for (let px = (pw * 0.16) | 0; px < pw; px++) {
        const u = px / pw, y0 = flowY(f, u), sl = (flowY(f, u + 0.004) - y0) / 0.004 / 900, fold = Math.min(1, Math.abs(sl) * 1.15);
        const gx = (px * g) | 0, rough = (N[((fi * 37 + 5) & 511) * 512 + ((gx >> 1) & 511)] - 0.5) * 1;
        const yt = (y0 - top + rough) * S, ph = f.h * S, a = Math.max(0, yt | 0), b = Math.min(hh, (yt + ph) | 0);
        for (let y = a; y < b; y++) {
          const v = (y - yt) / ph, gy = (y * g + fi * 61) | 0, n = N[(gy & 511) * 512 + (gx & 511)];
          const st = N[(((v * f.h * 0.55) | 0) + fi * 53 & 511) * 512 + (((px / S) * 0.018) | 0)];
          let dark = 0.015 + 0.42 * Math.pow(v, 3) + 0.07 * (st > 0.72 ? st - 0.4 : 0);
          let light = 0.26 * Math.pow(1 - v, 3.4); if (u > 0.58) { const m = 1 - 0.6 * Math.min(1, (u - 0.58) / 0.08); dark *= m; light *= m; }
          if (sl > 0) dark += fold * 0.46 * v; else light += fold * 0.34 * (1 - v);
          const q = n < dark ? dk : n > 1 - light ? lt : base, i = (y * pw + px) * 4;
          D[i] = q[0]; D[i + 1] = q[1]; D[i + 2] = q[2]; D[i + 3] = 255;
        }
        const e = Math.min(hh, (b + 26 * S) | 0);
        for (let y = b; y < e; y++) {
          const t = 1 - (y - b) / (26 * S), gy = (y * g) | 0;
          if (N[(gy & 511) * 512 + (gx & 511)] < t * t * 0.55) { const i = (y * pw + px) * 4; Q[i] = 15; Q[i + 1] = 23; Q[i + 2] = 42; Q[i + 3] = 150; }
        }
      }
      c.getContext('2d').putImageData(im, 0, 0); sh.getContext('2d').putImageData(si, 0, 0);
      return { c, sh, y: Math.round(top * S), a: this.layers ? this.layers[fi].a : 1 };
    });
    const tw = Math.round(pw * 0.17), th = Math.round(FH * PLEIN * S), t = canvasOf(tw, th), ti = t.getContext('2d').createImageData(tw, th), T = ti.data;
    for (let y = 0; y < th; y++) for (let x = 0; x < tw; x++) {
      const n = N[(((y * g) | 0) & 511) * 512 + (((x * g) | 0) & 511)], i = (y * tw + x) * 4;
      const l = 0.2 * Math.pow(1 - y / th, 2.4) * (0.35 + 0.65 * (x / tw)), q = n > 1 - l ? [52, 66, 116] : [15, 23, 42];
      T[i] = q[0]; T[i + 1] = q[1]; T[i + 2] = q[2]; T[i + 3] = 255;
    }
    t.getContext('2d').putImageData(ti, 0, 0); this.trunk = t;
    this.drawFlow();
    if (this.state.fw !== W || this.state.fh !== FH) this.setState({ fw: W, fh: FH });
  }
  drawFlow() {
    const cv = this.els.flow.current; if (!cv || !this.layers) return;
    const x = cv.getContext('2d'); x.clearRect(0, 0, cv.width, cv.height);
    FLOWS.map((f, i) => i).sort((a, b) => FLOWS[a].z - FLOWS[b].z).forEach((i) => {
      const L = this.layers[i];
      x.globalAlpha = L.a; x.globalCompositeOperation = 'source-atop'; x.drawImage(L.sh, 0, L.y);
      x.globalCompositeOperation = 'source-over'; x.drawImage(L.c, 0, L.y);
    });
    x.globalAlpha = 1; x.drawImage(this.trunk, 0, Math.round(FH * ((1 - PLEIN) / 2) * this.fs.S));
  }
  fadeFlow() {
    cancelAnimationFrame(this.rafs.fade);
    const step = () => {
      if (this.dead || !this.layers) return;
      const act = this.state.hover || this.state.flow; let more = false;
      this.layers.forEach((L, i) => { const g = !act || act === FLOWS[i].id ? 1 : 0.13; if (Math.abs(L.a - g) > 0.01) { L.a = still() ? g : L.a + (g - L.a) * 0.24; more = true; } else L.a = g; });
      this.drawFlow(); if (more) this.rafs.fade = requestAnimationFrame(step);
    };
    step();
  }
  componentDidUpdate(pp, ps) {
    const s = this.state;
    if (!ps || ps.hover !== s.hover || ps.flow !== s.flow) { const k = (s.hover || '') + '/' + (s.flow || ''); if (k !== this.fk) { this.fk = k; this.fadeFlow(); } }
  }
  runDots() {
    const P = [], tot = 2822;
    FLOWS.forEach((f, fi) => { const n = Math.round((f.v / tot) * 150) + 6; for (let i = 0; i < n; i++) P.push({ f, fi, u: Math.random(), v: 0.08 + Math.random() * 0.84, s: 0.035 + Math.random() * 0.06, r: 1 + Math.random() * 1.7, w: Math.random() < 0.62 }); });
    let last = 0;
    const step = (t) => {
      if (this.dead) return;
      this.rafs.dots = requestAnimationFrame(step);
      if (this.seen.flow === false) return;
      const dt = Math.min(0.05, (t - last) / 1000); last = t;
      const cv = this.els.dots.current; if (!cv || !this.fs) return;
      const x = cv.getContext('2d'), { W, S } = this.fs, act = this.state.hover || this.state.flow;
      x.setTransform(S, 0, 0, S, 0, 0); x.clearRect(0, 0, W, FH);
      for (const p of P) {
        p.u += p.s * dt * (act === p.f.id ? 2.4 : 1); if (p.u > 1.02) p.u = 0.16;
        if (p.u < 0.17 || (act && act !== p.f.id)) continue;
        const y = flowY(p.f, p.u) + p.v * p.f.h;
        x.fillStyle = p.w ? p.f.l : p.f.d; x.fillRect(p.u * W, y, p.r * 2.6, p.r);
      }
    };
    this.rafs.dots = requestAnimationFrame(step);
  }
  flowAt(e) {
    const b = this.els.flowBox.current.getBoundingClientRect(), u = (e.clientX - b.left) / b.width, y = ((e.clientY - b.top) / b.height) * FH;
    if (u < 0.17) return null;
    const hit = FLOWS.filter((f) => { const t = flowY(f, u); return y >= t - 8 && y <= t + f.h + 8; }).sort((a, z) => z.z - a.z)[0];
    return hit ? hit.id : null;
  }

  /* ---------- 2. Les ETF ---------- */
  etfItems() {
    if (this.items) return this.items;
    const d = ETF.d, out = [];
    for (let i = 0; i < d.length; i += 5) {
      const sf = parseInt(d[i + 4], 36), k = i / 5;
      out.push({ i: k, v: parseInt(d.slice(i, i + 3), 36) / 10, c: parseInt(d[i + 3], 36), s: sf % 11, f: sf > 10 ? 1 : 0, n: ETF.n[k] || '' });
    }
    return (this.items = out);
  }
  layoutFor(mode, W, H) {
    const it = this.etfItems(), n = it.length, R = new Float32Array(n * 7), labels = [];
    const put = (col, dim) => (o, x, y, w, h) => { const j = o.i * 7, c = typeof col === 'function' ? col(o) : col; R[j] = x; R[j + 1] = y; R[j + 2] = w; R[j + 3] = h; R[j + 4] = c[0] * dim(o); R[j + 5] = c[1] * dim(o); R[j + 6] = c[2] * dim(o); };
    if (mode === 1) {
      const ramp = RAMP.map(rgb);
      squarify(it, 0, 0, W, H, put((o) => { const t = clamp(Math.log(o.i + 1) / Math.log(n), 0, 0.999) * 4, a = t | 0, q = t - a; return ramp[a].map((v, z) => v + (ramp[a + 1][z] - v) * q); }, () => 1));
      return { R, labels };
    }
    const key = mode === 0 ? 'f' : mode === 2 ? 'c' : 's', groups = {};
    it.forEach((o) => { (groups[o[key]] = groups[o[key]] || { k: o[key], v: 0, l: [] }).l.push(o); groups[o[key]].v += o.v; });
    const L = Object.values(groups).sort((a, b) => (mode === 2 ? (a.k === 13) - (b.k === 13) : 0) || b.v - a.v);
    squarify(L, 0, 0, W, H, (g, x, y, w, h) => {
      const col = rgb(mode === 0 ? ['#2B3FE0', '#FFC22E'][g.k] : mode === 2 ? CC[g.k] : SC[g.k]);
      const name = mode === 0 ? ['MSCI World', 'Émergents'][g.k] : mode === 2 ? (g.k === 13 ? 'Tous les autres' : COUNTRY[ETF.c[g.k]]) : ETF.s[g.k];
      const p = mode === 0 ? 0 : 2; let rank = 0;
      squarify(g.l, x + p, y + p, w - 2 * p, h - 2 * p, (o, a, b, c, d) => { const q = mode === 0 ? 1 : 0.9 + 0.1 * Math.cos(rank++ * 2.4); put(col, () => q)(o, a, b, c, d); });
      labels.push({ name, v: mode === 0 ? [8000, 2000][g.k] : g.v, x, y, w, h, lum: col[0] * 0.3 + col[1] * 0.59 + col[2] * 0.11 });
    });
    return { R, labels };
  }
  layoutEtf(now) {
    const cv = this.els.etf.current; if (!cv) return;
    this.es = this.size(this.els.etfBox.current, cv, 2);
    this.lay = this.layoutFor(this.state.mode, this.es.W, this.es.H);
    if (now) { this.cur = this.lay.R.slice(); this.et = 1; this.drawEtf(); }
  }
  setMode(m) {
    clearTimeout(this.timers.etf);
    this.from = this.cur ? this.cur.slice() : null; this.fromMode = this.state.mode;
    this.state.mode = m; this.setState({ mode: m }); this.layoutEtf(false);
    cancelAnimationFrame(this.rafs.etf); this.hideTip();
    if (still() || !this.from) { this.cur = this.lay.R.slice(); this.et = 1; this.drawEtf(); return; }
    const t0 = performance.now(), R = this.lay.R, F = this.from, n = R.length / 7, spread = 0.45, dur = 1500;
    const step = (t) => {
      if (this.dead) return;
      const p = clamp((t - t0) / dur, 0, 1); this.et = p;
      for (let i = 0; i < n; i++) {
        const q = ease(clamp((p - (i / n) * spread) / (1 - spread), 0, 1)), j = i * 7;
        for (let k = 0; k < 7; k++) this.cur[j + k] = F[j + k] + (R[j + k] - F[j + k]) * q;
      }
      this.drawEtf(); if (p < 1) this.rafs.etf = requestAnimationFrame(step);
    };
    this.rafs.etf = requestAnimationFrame(step);
  }
  drawEtf() {
    const cv = this.els.etf.current; if (!cv || !this.cur) return;
    const x = cv.getContext('2d'), { W, H, S } = this.es, C = this.cur, m = this.state.mode, solid = m === 0 && this.et >= 1, it = this.etfItems();
    x.setTransform(S, 0, 0, S, 0, 0); x.fillStyle = INK; x.fillRect(0, 0, W, H);
    for (let i = it.length - 1; i >= 0; i--) {
      const j = i * 7, w = C[j + 2], h = C[j + 3], g = solid ? -0.4 : Math.min(1, Math.min(w, h) * 0.09);
      x.fillStyle = 'rgb(' + (C[j + 4] | 0) + ',' + (C[j + 5] | 0) + ',' + (C[j + 6] | 0) + ')';
      x.fillRect(C[j] + g, C[j + 1] + g, w - 2 * g, h - 2 * g);
    }
    if (!this.veil || this.veil.width !== Math.ceil(W) || this.veil.height !== H) {
      const N = grain(), vw = Math.ceil(W), v = (this.veil = canvasOf(vw, H)), im = v.getContext('2d').createImageData(vw, H), D = im.data;
      for (let y = 0; y < H; y++) for (let k = 0; k < vw; k++) if (N[(y & 511) * 512 + (k & 511)] < 0.03 + 0.2 * Math.pow(y / H, 2.4)) { const z = (y * vw + k) * 4; D[z] = 15; D[z + 1] = 23; D[z + 2] = 42; D[z + 3] = 110; }
      v.getContext('2d').putImageData(im, 0, 0);
    }
    x.drawImage(this.veil, 0, 0, W, H);
    const a = clamp((this.et - 0.72) / 0.28, 0, 1); if (!a) return;
    x.globalAlpha = a; x.textBaseline = 'alphabetic';
    if (m === 1) for (let i = 0; i < ETF.n.length; i++) {
      const j = i * 7, w = C[j + 2], h = C[j + 3], nm = ETF.n[i]; if (w < 44 || h < 24) continue;
      x.font = '100px ' + DISP; const tw = x.measureText(nm).width / 100, z = Math.min((w - 18) / tw, h * 0.34, 58); if (z < 9) continue;
      x.fillStyle = C[j + 4] * 0.3 + C[j + 5] * 0.59 + C[j + 6] * 0.11 > 118 ? INK : '#FFFFFF';
      x.font = z + 'px ' + DISP; x.fillText(nm, C[j] + 9, C[j + 1] + z * 0.92 + 7);
      if (h > z * 1.2 + 34 && w > 70) { x.font = '600 ' + clamp(z * 0.5, 13, 22) + 'px "Special Gothic", sans-serif'; x.fillText(eur(it[i].v, 0), C[j] + 9, C[j + 1] + h - 10); }
    } else for (const g of this.lay.labels) {
      if (g.w < 62 || g.h < 40) continue;
      x.font = '100px ' + DISP; const tw = x.measureText(g.name).width / 100, z = Math.min((g.w - (m ? 34 : 76)) / tw, g.h * 0.26, 92); if (z < 9) continue;
      const v = eur(g.v, 0), z2 = clamp(z * 0.52, 12, 40); x.font = z2 + 'px ' + DISP; const vw = x.measureText(v).width, two = g.h > z + z2 + (m ? 40 : 84);
      if (m !== 0) { x.fillStyle = INK; x.fillRect(g.x + 6, g.y + 6, Math.max(tw * z, two ? vw : 0) + 20, z * 1.12 + (two ? z2 * 1.25 : 0) + 12); }
      x.fillStyle = m !== 0 || g.lum < 118 ? '#FFFFFF' : INK; const o = m === 0 ? 34 : 0;
      x.font = z + 'px ' + DISP; x.fillText(g.name, g.x + 16 + o * 0.6, g.y + 10 + z * 0.92 + o);
      if (two) { x.font = z2 + 'px ' + DISP; x.fillText(v, g.x + 16 + o * 0.6, g.y + 14 + z * 1.08 + z2 * 0.95 + o * 1.3); }
    }
    x.globalAlpha = 1;
  }
  hideTip() { const t = this.els.tip.current; if (t) t.style.visibility = 'hidden'; }
  tipAt(e) {
    const t = this.els.tip.current, b = this.els.etfBox.current.getBoundingClientRect(); if (!t || this.et < 1 || this.state.mode === 0) return this.hideTip();
    const k = this.es.W / b.width, mx = (e.clientX - b.left) * k, my = (e.clientY - b.top) * k, C = this.cur, it = this.etfItems();
    for (let i = 0; i < it.length; i++) {
      const j = i * 7; if (mx < C[j] || my < C[j + 1] || mx > C[j] + C[j + 2] || my > C[j + 1] + C[j + 3]) continue;
      const o = it[i], ct = o.c === 13 ? '' : COUNTRY[ETF.c[o.c]] + ', ';
      t.textContent = (o.n ? o.n + ', ' : '') + ct + (ct ? ETF.s[o.s].toLowerCase() : ETF.s[o.s]) + ' : ' + eur(o.v);
      t.style.visibility = 'visible'; t.style.transform = 'translate(' + clamp(mx + 16, 0, this.es.W - t.offsetWidth - 8) + 'px,' + clamp(my - 54, 4, this.es.H - 50) + 'px)';
      return;
    }
    this.hideTip();
  }

  /* ---------- 3. Un an de prélèvements ---------- */
  setupBalls() {
    const cv = this.els.balls.current; if (!cv) return;
    const old = this.bs; this.bs = this.size(this.els.ballBox.current, cv, 2);
    const libre = Math.max(200, this.bs.H - this.els.ballTop.current.offsetHeight - 50); // le tas s'arrête sous le texte
    const k = clamp(Math.sqrt((this.bs.W * libre * 0.6) / (Math.PI * 895)), 4.5, 15); this.rad = SUBS.map((s) => k * Math.sqrt(s.p)); this.sprites = null;
    if (!this.world || !old || old.W !== this.bs.W || old.H !== this.bs.H) { this.world = []; if (this.state.month) { for (let m = 0; m < this.state.month; m++) { this.stack = m * 260; this.drop(m); } this.stack = 0; for (let i = 0; i < 1700; i++) this.physics(); } }
    this.drawBalls();
  }
  sprite(k) {
    if (!this.sprites) this.sprites = [];
    if (this.sprites[k]) return this.sprites[k];
    const N = grain(), S = this.bs.S, r = this.rad[k], R = Math.ceil(r * S), c = canvasOf(2 * R, 2 * R), x = c.getContext('2d'), im = x.createImageData(2 * R, 2 * R), D = im.data, s = SUBS[k], b = rgb(s.c), d = rgb(s.d);
    for (let y = 0; y < 2 * R; y++) for (let q = 0; q < 2 * R; q++) {
      const nx = (q - R + 0.5) / R, ny = (y - R + 0.5) / R, rr = nx * nx + ny * ny; if (rr > 1) continue;
      const e = Math.hypot(nx + 0.32, ny + 0.36), n = N[(((y * 1.15) / S | 0) + k * 90 & 511) * 512 + ((q * 1.15) / S | 0)], z = n < 0.01 + 0.44 * Math.pow(clamp((e - 0.5) / 0.95, 0, 1), 1.8) ? d : b, i = (y * 2 * R + q) * 4;
      D[i] = z[0]; D[i + 1] = z[1]; D[i + 2] = z[2]; D[i + 3] = rr > 0.965 ? 255 * clamp((1 - Math.sqrt(rr)) * R, 0, 1) : 255;
    }
    x.putImageData(im, 0, 0);
    const words = r > 34 ? s.n.split(/[ ]/) : [s.n]; x.font = '100px ' + DISP;
    const w = Math.max(...words.map((t) => x.measureText(t).width)) / 100, z = Math.min((1.62 * R) / w, R * 0.46);
    x.font = z + 'px ' + DISP; x.textAlign = 'center'; x.fillStyle = s.t;
    words.forEach((t, i) => x.fillText(t, R, R + z * 0.34 + (i - (words.length - 1) / 2) * z * 0.98 - z * 0.42));
    x.font = '600 ' + Math.max(z * 0.72, 9 * S) + 'px "Special Gothic", sans-serif'; x.fillText(eur(s.p), R, R + z * 0.34 + (words.length * 0.5 + 0.42) * z);
    return (this.sprites[k] = c);
  }
  drop(m, only) {
    const { W } = this.bs;
    SUBS.forEach((s, k) => {
      if (this.state.off[k] || (only !== undefined && only !== k)) return;
      const x = W * (0.12 + 0.76 * (((m * 0.381966 + k * 0.27) % 1))), y = -this.rad[k] - 30 - k * 60 - (this.stack || 0);
      this.world.push({ k, x, y, px: x - (Math.random() - 0.5) * 5, py: y - 5, a: (Math.random() - 0.5) * 0.7 });
    });
  }
  physics() {
    const w = this.world, { W, H } = this.bs, m = this.mouse; let e = 0;
    for (const b of w) {
      const vx = (b.x - b.px) * 0.992, vy = (b.y - b.py) * 0.995; b.px = b.x; b.py = b.y; b.x += vx; b.y += vy + 0.32; e = Math.max(e, Math.abs(vx) + Math.abs(vy)); b.vx = vx;
    }
    for (let q = 0; q < 7; q++) {
      for (let i = 0; i < w.length; i++) for (let j = i + 1; j < w.length; j++) {
        const a = w[i], b = w[j], dx = b.x - a.x, dy = b.y - a.y, r = this.rad[a.k] + this.rad[b.k], d2 = dx * dx + dy * dy;
        if (d2 >= r * r || !d2) continue;
        const d = Math.sqrt(d2), o = ((r - d) / d) * 0.5, ma = this.rad[a.k] ** 2, mb = this.rad[b.k] ** 2, fa = (2 * mb) / (ma + mb), fb = 2 - fa;
        a.x -= dx * o * fa; a.y -= dy * o * fa; b.x += dx * o * fb; b.y += dy * o * fb;
      }
      for (const b of w) {
        const r = this.rad[b.k];
        if (b.y > H - r) { b.y = H - r; b.px += (b.x - b.px) * 0.05; }
        if (b.x < r) b.x = r; if (b.x > W - r) b.x = W - r;
        if (m) { const dx = b.x - m.x, dy = b.y - m.y, d = Math.hypot(dx, dy) || 1, R = r + 26; if (d < R) { b.x += (dx / d) * (R - d) * 0.35; b.y += (dy / d) * (R - d) * 0.35; } }
      }
    }
    for (const b of w) b.a += clamp((b.x - b.px) / this.rad[b.k], -0.12, 0.12) * 0.85;
    return e;
  }
  drawBalls() {
    const cv = this.els.balls.current; if (!cv || !this.world || !this.bs) return;
    const x = cv.getContext('2d'), { W, H, S } = this.bs; x.setTransform(S, 0, 0, S, 0, 0); x.clearRect(0, 0, W, H);
    for (const b of this.world) { const r = this.rad[b.k]; x.save(); x.translate(b.x, b.y); x.rotate(b.a); x.drawImage(this.sprite(b.k), -r, -r, 2 * r, 2 * r); x.restore(); }
  }
  runBalls() {
    if (this.ballOn || still()) return;
    this.ballOn = true; let calm = 0, last = performance.now(), acc = 0;
    const step = (t) => {
      if (this.dead) return;
      acc = Math.min(acc + (t - last) / 1000, 0.05); last = t; let e = 1;
      while (acc > 1 / 90) { e = this.physics(); acc -= 1 / 90; }
      this.drawBalls(); calm = e < 0.35 && !this.pouring && !this.mouse ? calm + 1 : 0;
      if (calm < 70) this.rafs.balls = requestAnimationFrame(step); else this.ballOn = false;
    };
    this.rafs.balls = requestAnimationFrame(step);
  }
  pour() {
    clearTimeout(this.timers.pour); this.world = []; this.state.off = {}; this.setState({ off: {}, month: 0 }); 
    if (still()) { this.state.month = 12; this.setState({ month: 12 }); for (let m = 0; m < 12; m++) { this.stack = m * 200; this.drop(m); } this.stack = 0; for (let i = 0; i < 1500; i++) this.physics(); this.drawBalls(); return; }
    this.pouring = true; let m = 0;
    const next = () => { if (this.dead) return; this.drop(m); m++; this.setState({ month: m }); this.runBalls(); if (m < 12) this.timers.pour = setTimeout(next, 430); else this.pouring = false; };
    next();
  }
  popBall(e) {
    const b = this.els.ballBox.current.getBoundingClientRect(), k = this.bs.W / b.width, x = (e.clientX - b.left) * k, y = (e.clientY - b.top) * k;
    const hit = this.world.find((q) => Math.hypot(q.x - x, q.y - y) < this.rad[q.k]); if (!hit || this.pouring) return;
    this.world = this.world.filter((q) => q.k !== hit.k); this.setState({ off: { ...this.state.off, [hit.k]: true } }); if (still()) this.drawBalls(); this.runBalls();
  }

  /* ---------- 4. Le relevé ---------- */
  readAll() {
    clearTimeout(this.timers.st); if (still()) return this.setState({ read: this.state.read ? 0 : ROWS.length });
    if (this.state.read) { this.setState({ read: 0 }); this.timers.st = setTimeout(() => this.readStep(1), 1300); } else this.readStep(1);
  }
  readStep(n) { if (this.dead) return; this.setState({ read: n }); if (n < ROWS.length) this.timers.st = setTimeout(() => this.readStep(n + 1), 460); }

  /* ---------- 5. La banque ---------- */
  syncAll() {
    clearTimeout(this.timers.bk0); clearTimeout(this.timers.bk); if (still()) return this.setState({ sync: SYNC.length });
    this.setState({ sync: 0 }); this.timers.bk = setTimeout(() => this.syncStep(1), 700);
  }
  syncStep(n) { if (this.dead) return; this.setState({ sync: n }); if (n < SYNC.length) this.timers.bk = setTimeout(() => this.syncStep(n + 1), 620); }

  /* ---------- 6. Claude ---------- */
  play(i) {
    clearTimeout(this.timers.talk); const T = TALK[i], go = (ms, fn) => { this.timers.talk = setTimeout(() => !this.dead && fn(), ms); };
    if (still()) return this.setState({ talk: i, ph: 4, typed: 99, words: 99 });
    this.setState({ talk: i, ph: 0, typed: 0, words: 0 });
    const nw = T.a.split(' ').length;
    const say = (w) => { this.setState({ ph: 4, words: w }); if (w < nw) go(62, () => say(w + 1)); };
    const type = (c) => { this.setState({ typed: c }); if (c < T.ask.length) go(58, () => type(Math.min(T.ask.length, c + 2))); else go(420, () => { this.setState({ ph: 1 }); go(650, () => { this.setState({ ph: 2 }); go(750, () => { this.setState({ ph: 3 }); go(1100, () => say(1)); }); }); }); };
    go(350, () => type(2));
  }

  async copyCmd() {
    let ok = false; try { await navigator.clipboard.writeText(CMD); ok = true; } catch (e) { ok = false; }
    this.setState({ copied: ok ? 'Copiée' : 'Sélectionnez la ligne' }); clearTimeout(this.timers.copy); this.timers.copy = setTimeout(() => this.setState({ copied: '' }), 2200);
  }

  renderVals() {
    const s = this.state, active = s.hover || s.flow, cur = FLOWS.find((f) => f.id === active);
    const per = SUBS.reduce((t, x, i) => t + (s.off[i] ? 0 : x.p), 0), gone = SUBS.filter((x, i) => s.off[i]).map((x) => x.n);
    const T = TALK[s.talk], mx = Math.max(...T.rows.map((r) => r[1])), done = s.read >= ROWS.length;
    const tab = (on, bg = INK, fg = '#FFFFFF', off = INK) => ({ bg: on ? bg : 'transparent', fg: on ? fg : off });
    return {
      rootClass: s.mask ? 'mask' : '', masked: s.mask,
      maskLabel: s.mask ? 'Afficher les montants' : 'Flouter les montants', toggleMask: () => this.setState({ mask: !s.mask }),
      // Au doigt, le navigateur simule un survol avant le clic : il garderait le détail ouvert au second appui
      flowMove: (e) => { if (tactile()) return; const id = this.flowAt(e); if (id !== this.state.hover) this.setState({ hover: id }); },
      flowLeave: () => this.setState({ hover: null }),
      flowClick: (e) => { const id = this.flowAt(e); this.setState({ flow: id === s.flow ? null : id }); },
      flows: FLOWS.map((f) => { const h = Math.max(f.h, 26), dim = active && active !== f.id; return { name: f.name, amount: eur(f.v, 0), on: s.flow === f.id, over: (e) => { if (e.target.matches(':focus-visible')) this.setState({ flow: f.id }); }, top: f.yr + f.h / 2 - h / 2 + 'px', h: h + 'px', size: clamp(Math.min(f.h * 0.74, (s.fw || 1440) * (f.v > 500 ? 0.023 : 0.0165)), 11, 40).toFixed(1) + 'px', color: !dim && (f.id === 'logement' || f.id === 'investi') ? '#FFFFFF' : INK }; }),
      idle: !cur, detailTitle: cur ? cur.name : (tactile() ? 'Touchez' : 'Passez sur') + ' un ruban pour voir le détail.',
      lines: cur ? cur.lines.map((l) => ({ n: l[0], a: eur(l[1]) })) : [],
      shots: SHOTS.map((n, i) => ({ name: n, on: s.shot === i, pick: () => this.setState({ shot: i }), ...tab(s.shot === i) })),
      is0: s.shot === 0, is1: s.shot === 1, is2: s.shot === 2, is3: s.shot === 3, is4: s.shot === 4, is5: s.shot === 5,
      modes: MODES.map((m, i) => ({ name: m[0], on: s.mode === i, pick: () => this.setMode(i), ...tab(s.mode === i, '#FFFFFF', INK, '#FFFFFF') })), etfText: MODES[s.mode][1],
      etfMove: (e) => this.tipAt(e), etfLeave: () => this.hideTip(),
      yearly: eur(per * s.month), yearLabel: gone.length ? (per ? 'par an sans ' + gone.join(', ') : 'par an. Tout est résilié.') : s.month >= 12 ? 'par an' : s.month ? 'fin ' + MONTHS[s.month - 1] : 'au 1er janvier',
      replayBalls: () => this.pour(), ballClick: (e) => this.popBall(e),
      ballMove: (e) => { const b = this.els.ballBox.current.getBoundingClientRect(), k = this.bs.W / b.width; this.mouse = { x: (e.clientX - b.left) * k, y: (e.clientY - b.top) * k }; clearTimeout(this.timers.mouse); this.timers.mouse = setTimeout(() => { this.mouse = null; }, 500); this.runBalls(); },
      ballLeave: () => { this.mouse = null; },
      stTitle: done ? 'Et ça, c\'est le même relevé dans Numera.' : 'Ça, c\'est votre relevé de banque.', readLabel: done ? 'Revoir l\'original' : 'Lire le relevé', replayRead: () => this.readAll(),
      rows: ROWS.map((r, i) => { const d = i < s.read; return { raw: r[0], rawAmt: r[1], name: r[2], amt: r[3], note: r[4], c: r[5], deco: 'none', ord: 3, done: d, ro: d ? 0 : 1, rt: d ? 'translateY(-14px)' : 'none', co: d ? 1 : 0, ct: d ? 'none' : 'translateY(14px)' }; }),
      scanTop: (s.read / ROWS.length) * 100 + '%', scanOp: s.read && !done ? 1 : 0,
      ops: SYNC.map((r, i) => { const d = i < s.sync; return { raw: r[0], rawAmt: r[1], name: r[2], amt: r[3], note: r[4], c: r[5], rc: d ? '#64748B' : INK, op: d ? 1 : 0, tr: d ? 'none' : 'translateX(-14px)' }; }),
      bk: { pipe: s.sync ? '100%' : '0%', label: s.sync >= SYNC.length ? 'Revoir l\'arrivée' : 'Relever le compte', etat: s.sync ? s.sync + (s.sync > 1 ? ' opérations reçues' : ' opération reçue') : 'En attente', solde: s.sync >= SYNC.length ? eur(2184.3) : NB, hl: s.sync >= SYNC.length ? '#FFC22E' : 'transparent' },
      replaySync: () => this.syncAll(),
      asks: TALK.map((t, i) => ({ text: t.ask, on: s.talk === i, pick: () => this.play(i), ...tab(s.talk === i) })),
      c: {
        q: T.ask, bubble: s.ph > 0 ? 1 : 0, tool: s.ph > 1 ? 1 : 0, dot: s.ph > 2 ? '0' : '50%', toolText: s.ph > 2 ? T.fait || 'Lu dans Numera' : 'Claude ouvre Numera', toolName: T.tool,
        answer: s.ph > 3 ? T.a.split(' ').slice(0, s.words).join(' ') : '', typed: s.ph === 0 && s.typed ? T.ask.slice(0, s.typed) : 'Posez une autre question', inputColor: s.ph === 0 && s.typed ? INK : '#64748B',
        next: () => this.play((s.talk + 1) % TALK.length), pipe: s.ph > 1 ? '100%' : '0%', panel: T.panel, totalLabel: T.tl, total: s.ph > 2 ? T.total : NB, hl: s.ph > 2 ? '#FFC22E' : 'transparent',
        rows: T.rows.map((r) => ({ n: r[0], a: s.ph > 2 ? eur(r[1]) : NB, w: s.ph > 2 ? (r[1] / mx) * 100 + '%' : '0%', c: T.c }))
      },
      copy: () => this.copyCmd(), copyLabel: s.copied || 'Copier'
    };
  }
}

const page = new Landing();
page.monter(document.querySelector('main').parentElement);
