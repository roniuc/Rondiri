const tg = window.Telegram?.WebApp;
tg?.ready(); tg?.expand();
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const color = c => /^#[0-9a-f]{3,8}$/i.test(c) ? c : '#6b4ef0';
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
let S, page = 'home', cat = 'Все', query = '', sort = 'pop', busy = false;
let cart = store.get('cart', []), sheet = null, top_ = { amount: 1000, method: 'sbp' };

const money = r => S.currency === 'USD' ? '$' + (r / S.usd_rate).toFixed(2) : r.toLocaleString('ru-RU') + ' ₽';
const date = t => new Date(t * 1000).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long' });
const stars = n => '★'.repeat(Math.round(n));
const prod = id => S.products.find(p => p.id === id);
const sq = p => `<span class="sq" style="--c:${color(p.color)}">${esc(p.icon)}</span>`;

async function api(path, body = {}) {
  const r = await fetch('/api/' + path, { method: 'POST', body: JSON.stringify(body),
    headers: { 'X-Init-Data': tg?.initData || '' } });
  const d = await r.json();
  if (!r.ok) throw Error(d.error);
  S = d;
  return d;
}
function toast(t) {
  $('#toast').textContent = t; $('#toast').hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => $('#toast').hidden = true, 3000);
}
function tearSound() {
  if (!store.get('sound', true)) return;
  try {
    const a = new AudioContext(), n = a.sampleRate * .25, buf = a.createBuffer(1, n, a.sampleRate), d = buf.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / n) * .3;
    const s = a.createBufferSource(); s.buffer = buf; s.connect(a.destination); s.start();
  } catch {}
}

const item = p => `<button class="item ${p.stock ? '' : 'out'}" data-product="${p.id}">${sq(p)}
  <span><b>${esc(p.title)}</b><small>${esc(p.subtitle)}</small><small>
  ${p.rating ? `<span class="stars">★</span> ${p.rating} · ${p.reviews} отз.` : esc(p.warranty)}
  ${p.stock && p.stock < 5 ? ` · осталось ${p.stock}` : ''}</small></span>
  <b>${p.stock ? money(p.price) + ' ›' : S.waitlist.includes(p.id) ? '✓ Ждём' : '🔔 Сообщить'}</b></button>`;
const reviewCard = r => `<div class="card"><span class="stars">${stars(r.stars)}</span> <span class="mute">${date(r.created)}</span>
  <p>${esc(r.text) || '<span class="mute">Без текста</span>'}</p><small class="mute">${esc(r.title)}</small></div>`;
const link = (to, title, sub) => `<button class="item" data-sheet="${to}"><span></span><span>${title}<small>${sub}</small></span>›</button>`;

function list() {
  let l = S.products.filter(p => (cat === 'Все' || (cat === 'Хиты' ? p.sold : p.category === cat)) &&
    `${p.title} ${p.subtitle}`.toLowerCase().includes(query.toLowerCase()));
  if (sort !== 'pop') l = [...l].sort((a, b) => a.price - b.price);
  return `<p class="mute">Товаров: ${l.length}</p>` + l.map(item).join('');
}

const views = {
  home() {
    const hot = S.products.filter(p => p.stock).slice(0, 7);
    const cats = [...new Set(S.products.map(p => p.category))];
    return `<div class="carousel" id="car">${hot.map(p => `<button class="ticket" style="--c:${color(p.color)}" data-product="${p.id}">
      <span>${esc(S.shop)}</span><em>${esc(p.icon)}</em><span><b>${esc(p.title)}</b><br>${esc(p.subtitle)}</span></button>`).join('')}</div>
      <div class="dots">${hot.map((_, i) => `<i class="${i ? '' : 'on'}"></i>`).join('')}</div><div id="hero"></div>
      <div class="row">${S.products.map(p => `<button class="app" data-product="${p.id}">${sq(p)}${esc(p.title.split(' ')[0])}</button>`).join('')}</div>
      ${S.last ? `<p class="mute" style="margin-top:14px">● Купили ${esc(S.last)}</p>` : ''}
      <div class="tiles">${cats.map((c, i) => `<button class="tile ${i > 1 ? 'wide' : ''}" data-cat="${esc(c)}"><b>${esc(c)}</b></button>`).join('')}</div>
      ${S.stats.reviews ? `<div class="set"><span class="rating">${S.stats.rating}</span><span><span class="stars">${stars(S.stats.rating)}</span><br>
        <span class="mute">Отзывов: ${S.stats.reviews}<br>Заказов: ${S.stats.orders}</span></span></div>
        <div class="row">${S.reviews.slice(0, 8).map(reviewCard).join('')}</div>
        <button class="item" data-sheet="reviews"><span></span><span>Читать отзывы</span>›</button>` : ''}
      ${link('support', 'Поддержка', 'Ответим и поможем с активацией')}${link('ref', 'Пригласить друга', 'Личная ссылка и начисления')}`;
  },
  catalog() {
    const cats = ['Все', 'Хиты', ...new Set(S.products.map(p => p.category))];
    return `<input class="field" id="q" placeholder="Что ищете?" value="${esc(query)}">
      <div class="chips">${cats.map(c => `<button class="chip ${c === cat ? 'on' : ''}" data-cat="${esc(c)}">${esc(c)}</button>`).join('')}</div>
      <div class="set"><span></span><button data-act="sort">⇅ ${sort === 'pop' ? 'Популярные' : 'Дешевле'}</button></div>
      <div id="list">${list()}</div>`;
  },
  orders() {
    return `<h1>Заказы</h1>` + (S.orders.map(o => `<p class="mute">${date(o.created)}</p><button class="item" data-order="${o.id}">${sq(o)}
      <span><b>${esc(o.title)}</b><small>${esc(o.subtitle)}</small><small>Выдан</small></span><b>${money(o.price)} ›</b></button>`).join('')
      || '<p class="mute">Заказов пока нет</p>');
  },
  cart() {
    const items = cart.map(prod).filter(Boolean);
    if (!items.length) return `<div class="center" style="margin-top:20vh"><h1>Корзина пуста</h1>
      <p class="mute">Добавьте несколько товаров и оплатите их одним движением.</p><br><button class="btn" data-go="catalog">Открыть каталог</button></div>`;
    return `<h1>Корзина</h1>` + items.map((p, i) => `<button class="item" data-remove="${i}">${sq(p)}<span><b>${esc(p.title)}</b><small>Нажмите, чтобы убрать</small></span><b>${money(p.price)}</b></button>`).join('')
      + `<br><button class="btn" data-act="checkout">Оплатить ${money(items.reduce((s, p) => s + p.price, 0))}</button>`;
  },
};

function hero() {
  const car = $('#car'); if (!car || !car.children.length) return;
  const mid = car.scrollLeft + car.clientWidth / 2;
  const els = [...car.children];
  const i = els.reduce((best, e, n) => Math.abs(e.offsetLeft + e.offsetWidth / 2 - mid) <
    Math.abs(els[best].offsetLeft + els[best].offsetWidth / 2 - mid) ? n : best, 0);
  const p = prod(+els[i].dataset.product);
  document.querySelectorAll('.dots i').forEach((d, n) => d.className = n === i ? 'on' : '');
  $('#hero').innerHTML = `<div class="center"><h1>${esc(p.title)}</h1><p class="mute">${esc(p.description)}</p></div>
    <div class="buy"><span><span class="mute">цена</span><br><b>${money(p.price)}</b></span><button class="btn" data-product="${p.id}">Выбрать →</button></div>
    <p class="center mute">${p.rating ? `<span class="stars">${stars(p.rating)}</span> ${p.rating} · отзывов: ${p.reviews} · ` : ''}в наличии</p><br>`;
}

const seg = (key, opts, cur) => `<span class="seg">${opts.map(([v, t]) => `<button class="${v === cur ? 'on' : ''}" data-set="${key}" data-val="${v}">${t}</button>`).join('')}</span>`;
const sheets = {
  balance: () => ['Баланс', `<div class="set"><h1>${money(S.balance)}</h1><button class="pill" data-sheet="topup">＋ Пополнить</button></div>
    <div class="set">Цены ${seg('currency', [['RUB', '₽'], ['USD', '$']], S.currency)}</div>
    <div class="set">Тема ${seg('theme', [['light', 'Светлая'], ['dark', 'Тёмная']], store.get('theme', 'dark'))}</div>
    <div class="set">Звук отрыва ${seg('sound', [['1', 'Есть'], ['0', 'Нет']], store.get('sound', true) ? '1' : '0')}</div>
    ${link('ref', 'Пригласить друга', '')}${link('support', 'Поддержка', '')}${link('reviews', 'Отзывы покупателей', '')}`],
  topup: () => {
    const m = S.methods.find(x => x.id === top_.method);
    const total = Math.ceil(top_.amount * (100 + m.fee) / 100 - 1e-9);
    return ['Пополнить баланс', `<input class="field" id="amount" inputmode="numeric" value="${top_.amount || ''}" aria-label="Сумма, ₽">
      <div class="chips">${[500, 1000, 2000, 5000].map(v => `<button class="chip ${v === top_.amount ? 'on' : ''}" data-amount="${v}">${v} ₽</button>`).join('')}</div>
      ${S.methods.map(x => `<button class="item" data-method="${x.id}"><span></span><span><b>${esc(x.name)}</b><small>${x.id === 'stars' ? '1 Star за 1 ₽' : `Комиссия ${x.fee}%, от ${x.min} ₽`}</small></span>${x.id === top_.method ? '✓' : ''}</button>`).join('')}
      <div class="set"><span class="mute">К оплате</span><b id="total">${total} ${m.id === 'stars' ? 'Stars' : '₽'}</b></div>
      <button class="btn" data-act="topup">Получить счёт</button>`];
  },
  product: id => {
    const p = prod(id);
    return [esc(p.title), `<p>${esc(p.subtitle)}</p><p class="mute">${esc(p.description)}<br>${esc(p.warranty)} · в наличии: ${p.stock}</p>
      <h1>${money(p.price)}</h1>${p.stock ? `<button class="btn" data-buy="${p.id}">Купить</button><br><br><button class="pill" data-add="${p.id}">В корзину</button>`
      : `<button class="btn" data-wait="${p.id}" ${S.waitlist.includes(p.id) ? 'disabled' : ''}>Сообщить о поступлении</button>`}`];
  },
  order: id => { const o = S.orders.find(x => x.id === id); return [`Заказ №${id}`, `<p>${esc(o.title)}</p><pre>${esc(o.content)}</pre>`]; },
  reviews: () => ['Отзывы покупателей', S.reviews.map(reviewCard).join('') || '<p class="mute">Отзывов пока нет</p>'],
  support: () => ['Поддержка', `<b>Чем помочь?</b><p class="mute">Ответ появится здесь и придёт в чат с ботом. Пароли и коды не присылайте.</p>
    ${S.support.map(m => `<div class="msg ${m.from_admin ? '' : 'me'}">${esc(m.text)}</div>`).join('')}
    <textarea class="field" id="msg" placeholder="Сообщение"></textarea><button class="btn" data-act="send">Отправить</button>`],
  ref: () => ['Пригласить друга', `<b>${S.ref.percent}% с покупок друзей</b><p class="mute">Начисления приходят на баланс через ${S.ref.hold} минут после покупки.</p>
    <pre>${esc(S.ref.link)}</pre><button class="pill" data-act="copy">Скопировать</button><br><br><button class="btn" data-act="share">Отправить в Telegram</button>
    <div class="set"><span>Друзей<br><b>${S.ref.friends}</b></span><span>Начислено<br><b>${money(S.ref.paid)}</b></span><span>Ожидает<br><b>${money(S.ref.pending)}</b></span></div>`],
};

function render() {
  $('#name').textContent = S.shop; document.title = S.shop;
  $('#bal').textContent = money(S.balance);
  $('#view').innerHTML = views[page]();
  document.querySelectorAll('nav button').forEach(b => b.classList.toggle('on', b.dataset.go === page));
  if (page === 'home') { hero(); $('#car')?.addEventListener('scroll', () => requestAnimationFrame(hero)); }
}
function open_(name, id) {
  sheet = [name, id];
  const [title, html] = sheets[name](id);
  $('#sheet').innerHTML = `<div class="head">${title}<button data-act="close" aria-label="Закрыть">✕</button></div>${html}`;
  $('#shade').hidden = false; tg?.BackButton?.show();
}
function close_() { sheet = null; $('#shade').hidden = true; tg?.BackButton?.hide(); }
tg?.BackButton?.onClick(close_);
function go(p) { close_(); page = p === 'search' ? 'catalog' : p; render(); scrollTo(0, 0); if (p === 'search') $('#q').focus(); }

async function purchase(ids) {
  if (!confirm(`Списать ${money(ids.reduce((s, i) => s + prod(i).price, 0))} с баланса?`)) return false;
  await api('buy', { ids }); tearSound(); toast('Готово! Товар в заказах и в чате');
  return true;
}

document.addEventListener('click', async e => {
  if (e.target.id === 'shade') return close_();
  const el = e.target.closest('button'); if (!el || !S || busy) return;
  const d = el.dataset;
  busy = true;
  try {
    if (d.go) go(d.go);
    else if (d.sheet) open_(d.sheet);
    else if (d.product) open_('product', +d.product);
    else if (d.order) open_('order', +d.order);
    else if (d.cat) { cat = d.cat; go('catalog'); }
    else if (d.add) { cart.push(+d.add); store.set('cart', cart); close_(); toast('Добавлено в корзину'); }
    else if (d.remove) { const ok = cart.filter(prod); ok.splice(+d.remove, 1); cart = ok; store.set('cart', cart); render(); }
    else if (d.buy) { if (await purchase([+d.buy])) go('orders'); }
    else if (d.wait) { await api('wait', { id: +d.wait }); open_('product', +d.wait); render(); }
    else if (d.amount) { top_.amount = +d.amount; open_('topup'); }
    else if (d.method) { top_.method = d.method; open_('topup'); }
    else if (d.set) {
      if (d.set === 'currency') await api('currency', { currency: d.val });
      else store.set(d.set, d.set === 'sound' ? d.val === '1' : d.val);
      document.documentElement.dataset.theme = store.get('theme', 'dark');
      render(); open_('balance');
    }
    else if (d.act === 'close') close_();
    else if (d.act === 'sort') { sort = sort === 'pop' ? 'price' : 'pop'; render(); }
    else if (d.act === 'checkout') { if (await purchase(cart.filter(prod))) { cart = []; store.set('cart', cart); go('orders'); } }
    else if (d.act === 'topup') {
      const r = await api('topup', top_);
      close_(); toast(r.payment.message);
      if (r.payment.url) tg?.openTelegramLink(r.payment.url);
      else if (top_.method === 'stars') tg?.close();
    }
    else if (d.act === 'send') { await api('support', { text: $('#msg').value }); open_('support'); }
    else if (d.act === 'copy') { await navigator.clipboard.writeText(S.ref.link); toast('Скопировано'); }
    else if (d.act === 'share') tg?.openTelegramLink('https://t.me/share/url?url=' + encodeURIComponent(S.ref.link));
  } catch (err) { toast(err.message); }
  finally { busy = false; }
});
document.addEventListener('input', e => {
  if (e.target.id === 'q') { query = e.target.value; $('#list').innerHTML = list(); }
  if (e.target.id === 'amount') {
    top_.amount = parseInt(e.target.value) || 0;
    const m = S.methods.find(x => x.id === top_.method);
    $('#total').textContent = Math.ceil(top_.amount * (100 + m.fee) / 100 - 1e-9) + (m.id === 'stars' ? ' Stars' : ' ₽');
  }
});

document.documentElement.dataset.theme = store.get('theme', 'dark');
for (let i = 0; i < 24; i++) $('#snow').insertAdjacentHTML('beforeend',
  `<span style="left:${Math.random() * 100}%;font-size:${8 + Math.random() * 10}px;animation-duration:${7 + Math.random() * 9}s;animation-delay:-${Math.random() * 12}s">❄</span>`);
api('state').then(() => { const h = location.hash.slice(1).split('&')[0]; if (views[h]) page = h; render(); })
  .catch(e => $('#view').innerHTML = `<p class="center">${esc(e.message)}</p>`);
