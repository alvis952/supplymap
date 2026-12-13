// SupplyMap accounts: email sign-in links (no passwords), plan from Supabase, watchlist synced across devices.
// Uses only the public (publishable) key; each user's data is protected by row-level security in the database.
window.SMAuth = (() => {
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const S = {db: null, user: null, profile: null, C: {}, subs: []};
  const emit = () => { paint(); S.subs.forEach(f => { try { f(); } catch (e) { /* ignore */ } }); };

  function loadLib() {
    if (window.supabase) return Promise.resolve();
    return new Promise((ok, no) => {
      const s = document.createElement('script');
      s.src = 'https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2/dist/umd/supabase.min.js';
      s.onload = ok; s.onerror = no; document.head.appendChild(s);
    });
  }

  async function loadProfile() {
    if (!S.user) { S.profile = null; return; }
    const {data} = await S.db.from('profiles').select('plan, pro_until, email_alerts').eq('id', S.user.id).maybeSingle();
    S.profile = data || {plan: 'free'};
  }

  const isPro = () => !!S.profile && ['pro', 'team'].includes(S.profile.plan) && (!S.profile.pro_until || new Date(S.profile.pro_until) > new Date(Date.now() - 864e5));
  const gating = () => !!S.C.pro_gating;

  // ---------- watchlist sync ----------
  async function pullWatch(local) {
    if (!S.user) return local;
    const {data, error} = await S.db.from('watchlist').select('industry, name');
    if (error) return local;
    const key = w => w.id + '|' + w.name, remote = data.map(r => ({id: r.industry, name: r.name}));
    const have = new Set(remote.map(key)), extra = local.filter(w => !have.has(key(w)));
    if (extra.length) await S.db.from('watchlist').insert(extra.map(w => ({industry: w.id, name: w.name})));
    return remote.concat(extra);
  }
  function pushWatch(id, name, on) {
    if (!S.user) return;
    (on ? S.db.from('watchlist').insert({industry: id, name}) : S.db.from('watchlist').delete().eq('industry', id).eq('name', name)).then(() => {});
  }

  // ---------- header button and panel ----------
  function paint() {
    const el = document.getElementById('acct'); if (!el) return;
    if (!S.db) { el.innerHTML = ''; return; }
    el.innerHTML = S.user
      ? `<button class="acct-btn" id="acctOpen" aria-haspopup="dialog">${isPro() ? '<span class="pro-dot">Pro</span>' : ''}${esc(S.user.email.split('@')[0])}</button>`
      : `<button class="acct-btn" id="acctOpen" aria-haspopup="dialog">Sign in</button>`;
    el.querySelector('#acctOpen').onclick = openPanel;
    const beta = document.querySelector('.beta'); if (beta) beta.hidden = gating() || isPro();
  }

  function openPanel() {
    let d = document.getElementById('acctDlg');
    if (!d) { d = document.createElement('dialog'); d.id = 'acctDlg'; d.className = 'acct-dlg'; document.body.appendChild(d); }
    if (S.user) {
      const p = S.profile || {};
      d.innerHTML = `<form method="dialog"><button class="x" aria-label="Close">×</button></form>
        <h2>Your account</h2><p class="muted">${esc(S.user.email)}</p>
        <p><b>Plan:</b> ${isPro() ? 'Pro' + (p.pro_until ? `, renews or ends ${esc(new Date(p.pro_until).toLocaleDateString())}` : '') : 'Free'}</p>
        ${isPro() ? '' : '<p><a class="btn" href="#pricing" id="toPricing">See Pro</a></p>'}
        <label class="chk"><input type="checkbox" id="alerts" ${p.email_alerts !== false ? 'checked' : ''}> Email me when a company on my watchlist changes</label>
        <p class="muted" style="font-size:13px">Your watchlist is saved to your account and shows on every device you sign in on.</p>
        <p><button class="btn ghost" id="out">Sign out</button></p>`;
      d.querySelector('#out').onclick = async () => { await S.db.auth.signOut(); d.close(); };
      const tp = d.querySelector('#toPricing'); if (tp) tp.onclick = () => d.close();
      d.querySelector('#alerts').onchange = async e => {
        await S.db.from('profiles').update({email_alerts: e.target.checked}).eq('id', S.user.id);
        if (S.profile) S.profile.email_alerts = e.target.checked;
      };
    } else {
      d.innerHTML = `<form method="dialog"><button class="x" aria-label="Close">×</button></form>
        <h2>Sign in to SupplyMap</h2><p class="muted">No password. We email you a link; click it and you're in.</p>
        <form id="signin"><label for="em" class="muted" style="display:block;font-weight:700;font-size:14px;margin-bottom:6px">Email</label>
        <input id="em" class="search" type="email" required autocomplete="email" placeholder="you@example.com" style="max-width:none">
        <p><button class="btn" type="submit">Email me a sign-in link</button></p></form><p id="msg" class="muted" role="status"></p>
        <p class="muted" style="font-size:13px">Paid for Pro? Use the same email you paid with.</p>`;
      d.querySelector('#signin').onsubmit = async e => {
        e.preventDefault();
        const email = d.querySelector('#em').value.trim(), msg = d.querySelector('#msg');
        msg.textContent = 'Sending…';
        const {error} = await S.db.auth.signInWithOtp({email, options: {emailRedirectTo: location.origin + location.pathname}});
        msg.textContent = error ? 'Could not send the link: ' + error.message : `Check ${email} for your sign-in link. You can close this.`;
      };
    }
    if (!d.open) d.showModal();
  }

  // checkout links carry the signed-in email, so the payment lands on the right account
  const checkout = url => {
    if (!url || !S.user) return url;
    try { const u = new URL(url); u.searchParams.set('customer_email', S.user.email); return u.toString(); } catch (e) { return url; }
  };

  async function init() {
    try { S.C = await fetch('config.json', {cache: 'no-cache'}).then(r => r.json()); } catch (e) { S.C = {}; }
    if (!S.C.supabase_url || !S.C.supabase_key) return;
    try { await loadLib(); } catch (e) { return; }
    S.db = window.supabase.createClient(S.C.supabase_url, S.C.supabase_key, {auth: {flowType: 'pkce', detectSessionInUrl: true, persistSession: true}});
    const {data} = await S.db.auth.getSession();
    S.user = data.session ? data.session.user : null;
    await loadProfile(); emit();
    if (location.search.includes('code=')) history.replaceState(null, '', location.pathname + location.hash);
    S.db.auth.onAuthStateChange(async (_ev, session) => {
      const u = session ? session.user : null;
      if ((u && u.id) === (S.user && S.user.id)) return;
      S.user = u; await loadProfile(); emit();
    });
  }
  const ready = init();

  return {ready, isPro, gating, pullWatch, pushWatch, checkout, open: openPanel,
    user: () => S.user, onChange: f => S.subs.push(f)};
})();
