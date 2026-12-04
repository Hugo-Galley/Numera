// Suivi Umami de la landing Numera : visites, replays de sessions et events.
// Chargé seulement sur numera.galleyhugo.com, et pas pour un navigateur exclu :
//   exclure le sien : https://numera.galleyhugo.com/?umami=off (une fois par navigateur)
//   réactiver :       https://numera.galleyhugo.com/?umami=on
// recorder.js ne respecte ni data-domains ni umami.disabled, d'où ce chargement conditionnel.
(function () {
  var HOST = 'numera.galleyhugo.com';
  var ID = '4d2f7676-77aa-4734-a9f6-4aad944adfdc';
  var KEY = 'umami.disabled';
  var store = null;
  try { store = window.localStorage; } catch (e) {}
  var flag = new URLSearchParams(location.search).get('umami');
  if (store && flag === 'off') { try { store.setItem(KEY, '1'); } catch (e) {} }
  if (store && flag === 'on') { try { store.removeItem(KEY); } catch (e) {} }
  if (flag) console.info('[umami] suivi ' + (flag === 'off' ? 'désactivé' : 'réactivé') + ' pour ce navigateur');
  var disabled = false;
  try { disabled = !!(store && store.getItem(KEY)); } catch (e) {}
  if (disabled || location.hostname !== HOST) return;

  function load(src, extra) {
    var s = document.createElement('script');
    s.defer = true;
    s.src = 'https://analytics.galleyhugo.com/' + src;
    s.setAttribute('data-website-id', ID);
    s.setAttribute('data-domains', HOST);
    for (var k in extra) s.setAttribute(k, extra[k]);
    document.head.appendChild(s);
  }
  load('script.js', { 'data-performance': 'true' });
  load('recorder.js', {});

  // Les events partent dès que le tracker est prêt ; avant, ils attendent ici.
  var queue = [];
  function track(name, data) {
    if (window.umami && window.umami.track) window.umami.track(name, data || {});
    else queue.push([name, data]);
  }
  var flush = setInterval(function () {
    if (!(window.umami && window.umami.track)) return;
    clearInterval(flush);
    queue.splice(0).forEach(function (q) { window.umami.track(q[0], q[1] || {}); });
  }, 300);
  setTimeout(function () { clearInterval(flush); }, 30000);

  var start = Date.now();
  var maxDepth = 0;
  var seen = {};
  function zone(el) {
    var z = el.closest('header, footer, section, .hero, .marquee');
    if (!z) return 'page';
    if (z.tagName === 'HEADER') return 'header';
    if (z.tagName === 'FOOTER') return 'footer';
    if (z.classList.contains('hero')) return 'hero';
    return z.id || 'page';
  }
  function text(el) { return (el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 60); }

  document.addEventListener('DOMContentLoaded', function () {
    // Clics sur les liens : démo, installation, GitHub, navigation, liens sortants
    document.addEventListener('click', function (e) {
      var a = e.target.closest('a');
      if (!a) return;
      var href = a.getAttribute('href') || '';
      var where = zone(a);
      if (href.indexOf('demo-budget') !== -1) track('cta_demo', { zone: where, label: text(a) });
      else if (href === '#installer') track('cta_installer', { zone: where, label: text(a) });
      else if (href.indexOf('github.com') !== -1) {
        var target = /releases/.test(href) ? 'releases' : /LICENSE/.test(href) ? 'licence' : 'repo';
        track('github_click', { zone: where, cible: target });
      } else if (a.classList.contains('skip')) track('skip_link');
      else if (a.classList.contains('logo')) track('logo_click', { zone: where });
      else if (href.charAt(0) === '#') track('nav_click', { section: href.slice(1), zone: where });
      else if (/^https?:/.test(href)) track('outbound_click', { url: href, zone: where });
    }, true);

    // Visite guidée : onglet choisi, à la souris ou au clavier
    document.querySelectorAll('.tab').forEach(function (t, i) {
      var name = text(t.querySelector('h3') || t).replace(/^\d+/, '');
      t.addEventListener('click', function (e) {
        track('tour_tab', { onglet: name, index: i + 1, via: e.detail === 0 ? 'clavier' : 'souris' });
      });
      t.addEventListener('keydown', function (e) {
        if (/^Arrow/.test(e.key)) track('tour_tab_keys', { depuis: name, touche: e.key });
      });
    });

    // Commande d'installation : bouton Copier, ou copie manuelle de la ligne
    var copy = document.getElementById('copy');
    if (copy) copy.addEventListener('click', function () {
      setTimeout(function () {
        var label = text(copy);
        track('install_copy', { resultat: /Copiée/.test(label) ? 'ok' : 'echec' });
      }, 100);
    });
    var term = document.querySelector('.term');
    if (term) term.addEventListener('copy', function () {
      track('install_copy_manual', { texte: String(window.getSelection()).slice(0, 80) });
    });
    document.addEventListener('copy', function (e) {
      if (term && term.contains(e.target)) return;
      track('text_copy', { zone: zone(e.target.nodeType === 1 ? e.target : e.target.parentElement), texte: String(window.getSelection()).slice(0, 80) });
    });

    // Survols qui montrent de l'intérêt : cartes « Et aussi », mode discret, capture du héros
    document.querySelectorAll('.bento .card').forEach(function (c) {
      var timer;
      c.addEventListener('mouseenter', function () {
        timer = setTimeout(function () { track('feature_hover', { carte: text(c.querySelector('h3') || c) }); }, 800);
      });
      c.addEventListener('mouseleave', function () { clearTimeout(timer); });
    });
    var frame = document.getElementById('hero-frame');
    if (frame) frame.addEventListener('click', function () { track('hero_screenshot_click'); });
    document.querySelectorAll('.shot-view img').forEach(function (img) {
      img.addEventListener('click', function () { track('tour_screenshot_click', { image: img.getAttribute('src') }); });
    });
    document.querySelectorAll('.qs li').forEach(function (q) {
      q.addEventListener('click', function () { track('claude_question_click', { question: text(q) }); });
    });

    // Sections vues (au moins 40 % à l'écran), une fois chacune
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        var id = e.target.id || 'hero';
        if (!e.isIntersecting || seen[id]) return;
        seen[id] = 1;
        track('section_view', { section: id, secondes: Math.round((Date.now() - start) / 1000) });
      });
    }, { threshold: 0.4 });
    document.querySelectorAll('.hero, section[id], .marquee, footer').forEach(function (s) { io.observe(s); });
    var chat = document.getElementById('chat');
    if (chat) new IntersectionObserver(function (es, o) {
      if (es[0].isIntersecting) { track('claude_chat_seen'); o.disconnect(); }
    }, { threshold: 0.6 }).observe(chat);
  });

  // Profondeur de défilement : 25, 50, 75, 100 %
  var marks = [25, 50, 75, 100];
  addEventListener('scroll', function () {
    var h = document.documentElement.scrollHeight - innerHeight;
    var p = h > 0 ? Math.round((scrollY / h) * 100) : 100;
    if (p > maxDepth) maxDepth = p;
    while (marks.length && p >= marks[0]) track('scroll_depth', { pourcent: marks.shift() });
  }, { passive: true });

  // Temps d'attention réel (onglet visible) : 15 s, 30 s, 60 s, 2 min, 5 min
  var active = 0;
  var steps = [15, 30, 60, 120, 300];
  setInterval(function () {
    if (document.visibilityState !== 'visible') return;
    active += 5;
    while (steps.length && active >= steps[0]) track('engaged_time', { secondes: steps.shift() });
  }, 5000);

  // Sortie : temps passé, profondeur atteinte, sections vues
  var sent = false;
  function leave() {
    if (sent) return;
    sent = true;
    track('page_exit', {
      secondes_actives: active,
      profondeur_max: maxDepth,
      sections: Object.keys(seen).join(','),
      nb_sections: Object.keys(seen).length,
    });
  }
  addEventListener('pagehide', leave);
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') leave();
    else sent = false;
  });

  // Contexte technique utile pour lire les sessions
  track('visit_context', {
    theme: matchMedia('(prefers-color-scheme: dark)').matches ? 'sombre' : 'clair',
    animations_reduites: matchMedia('(prefers-reduced-motion: reduce)').matches,
    largeur: innerWidth,
    tactile: 'ontouchstart' in window,
    arrivee: location.hash || '(aucune)',
  });
})();
