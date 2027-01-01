const $ = (id) => document.getElementById(id);

const QUALITIES = [2160, 1440, 1080, 720, 480, 360];
const CONTAINERS = [['mp4', 'MP4'], ['webm', 'WebM'], ['mkv', 'MKV']];
const AUDIO_FORMATS = [['mp3', 'MP3'], ['m4a', 'M4A'], ['opus', 'OPUS'], ['wav', 'WAV'], ['flac', 'FLAC']];
const BITRATES = [320, 256, 192, 128];
const NOTES = {
  m4a: '유튜브의 원본 음질 그대로 저장합니다.',
  opus: '유튜브의 원본 음질 그대로 저장합니다.',
  wav: '원본보다 음질이 좋아지지는 않으며, 파일 크기만 커질 수 있습니다.',
  flac: '원본보다 음질이 좋아지지는 않으며, 파일 크기만 커질 수 있습니다.',
};
// 이름, 설명, 작은 그림에 쓸 바탕·칸·주 색. 실제 색은 style.css에 있다.
const THEMES = [
  ['auto', '자동', 'PC 설정 따라 한지·먹'],
  ['hanji', '한지', '따뜻한 미색 · 쪽빛', '#f3f1ec', '#ffffff', '#3446a8'],
  ['cheongja', '청자', '옅은 비취 · 청록', '#ecf1ee', '#ffffff', '#2a7468'],
  ['hongmae', '홍매', '연분홍 · 연지', '#f7f0ef', '#ffffff', '#a33a5c'],
  ['meok', '먹', '어두운 먹색', '#111319', '#20242d', '#9aa8f5'],
  ['nam', '남색 밤', '깊은 남색 · 옥색', '#0d1830', '#192a4b', '#6fd6c3'],
];
const LOGIN_CODES = ['age', 'bot', 'login'];

const qualityLabel = (q) => (q === 2160 ? '2160p (4K)' : `${q}p`);
const formatLabel = (f) => [...CONTAINERS, ...AUDIO_FORMATS].find(([id]) => id === f)[1];

const state = {
  video: null,
  mode: 'video', quality: 1080, container: 'mp4', audio: 'mp3', bitrate: 320,
  login: null, window: false, jobs: [], loading: 0, busy: false,
};

async function api(method, path, body, raw = false) {
  const headers = { 'X-Downloader': '1' };
  if (body !== undefined && !raw) headers['Content-Type'] = 'application/json';
  let response;
  try {
    response = await fetch(`api/${path}`, { method, headers, body: raw || body === undefined ? body : JSON.stringify(body) });
  } catch {
    throw new Error('프로그램이 꺼져 있습니다. Youtube Downloader를 다시 실행해 주세요.');
  }
  const isJson = (response.headers.get('content-type') || '').includes('json');
  const data = isJson ? await response.json() : null;
  if (!response.ok) {
    const error = new Error(data?.message || `요청을 처리하지 못했습니다. (${response.status})`);
    error.code = data?.code;
    throw error;
  }
  return data;
}

function make(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', 'icon');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', `#i-${name}`);
  svg.append(use);
  return svg;
}

/* 색상 테마 */

function preview([, , , back, card, primary]) {
  const screen = make('span', { className: 'screen' }, make('i'), make('i'), make('i'), make('i'));
  for (const [name, value] of Object.entries({ back, card, primary })) screen.style.setProperty(`--${name}`, value);
  return screen;
}

$('themes').append(...THEMES.map((theme) => {
  const [id, name, about] = theme;
  const input = make('input', { type: 'radio', name: 'theme', value: id, checked: id === document.documentElement.dataset.theme, onchange: () => {
    document.documentElement.dataset.theme = id;
    api('PUT', 'theme', { theme: id }).catch(() => {}); // 저장하지 못해도 지금 화면은 바뀐다
  } });
  const screens = id === 'auto' ? [preview(THEMES[1]), preview(THEMES[4])] : [preview(theme)]; // 자동은 반은 한지, 반은 먹
  const picture = make('span', { className: 'screens' }, ...screens);
  picture.setAttribute('aria-hidden', 'true');
  return make('label', {}, input, picture, make('strong', {}, icon('check'), name), make('small', { textContent: about }));
}));

/* 영상과 옵션 */

function chips(label, options, selected, pick) {
  const group = make('div', { className: 'group' }, make('span', { textContent: label }));
  group.setAttribute('role', 'group');
  group.setAttribute('aria-label', label);
  const row = make('div', { className: 'chips' });
  for (const [value, text, enabled = true] of options) {
    const button = make('button', { type: 'button', textContent: text, disabled: !enabled, onclick: () => { pick(value); drawVideo(); } });
    button.dataset.key = `${label}:${value}`;
    button.setAttribute('aria-pressed', value === selected);
    row.append(button);
  }
  group.append(row);
  return group;
}

function options() {
  if (state.mode === 'video') return { mode: 'video', format: state.container, quality: state.quality };
  return { mode: 'audio', format: state.audio, ...(state.audio === 'mp3' && { bitrate: state.bitrate }) };
}

function describe(o) {
  if (o.mode === 'video') return ['영상', qualityLabel(o.quality), formatLabel(o.format)];
  return ['음원', formatLabel(o.format), ...(o.bitrate ? [`${o.bitrate} kbps`] : [])];
}

function drawVideo() {
  const { video } = state;
  $('empty').hidden = Boolean(video) || !$('login-needed').hidden;
  $('empty-title').textContent = state.busy ? '영상을 불러오는 중입니다' : '받고 싶은 영상이 있나요?';
  $('loading').hidden = !state.busy;
  if (!state.busy) $('empty-text').textContent = '링크를 붙여넣으면 바로 불러옵니다.';
  $('video').hidden = !video;
  if (!video) return;
  const focused = document.activeElement?.dataset?.key;
  const isVideo = state.mode === 'video';

  $('title').textContent = video.title;
  $('channel').textContent = video.channel || '';
  $('length').textContent = video.duration ? clock(video.duration) : '';
  if ($('thumbnail').getAttribute('src') !== video.thumbnail) $('thumbnail').src = video.thumbnail;
  $('thumbnail').hidden = !isVideo || !video.thumbnail;
  $('wave').toggleAttribute('hidden', isVideo);
  $('play').hidden = !video.playable || Boolean(player());
  $('watch').hidden = video.playable;
  $('watch').href = video.url;

  $('modes').replaceChildren(...[['video', '영상'], ['audio', '음원']].map(([id, text]) => {
    const button = make('button', { type: 'button', onclick: () => { state.mode = id; drawVideo(); } }, icon(id), text);
    button.dataset.key = id;
    button.setAttribute('aria-pressed', id === state.mode);
    return button;
  }));
  const groups = isVideo
    ? [chips('화질', QUALITIES.map((q) => [q, qualityLabel(q), video.qualities.includes(q)]), state.quality, (v) => { state.quality = v; }),
      chips('파일 형식', CONTAINERS, state.container, (v) => { state.container = v; })]
    : [chips('음원 형식', AUDIO_FORMATS, state.audio, (v) => { state.audio = v; })];
  if (!isVideo && state.audio === 'mp3') {
    groups.push(chips('음질', BITRATES.map((b) => [b, `${b} kbps`]), state.bitrate, (v) => { state.bitrate = v; }));
  }
  $('groups').replaceChildren(...groups);

  const impossible = video.live || (isVideo && !video.qualities.length);
  $('note').textContent = video.live ? '실시간 방송은 끝난 뒤에 받을 수 있습니다.'
    : impossible ? '받을 수 있는 영상 화질이 없습니다.'
      : isVideo ? '' : NOTES[state.audio] || '';
  const [kind, ...rest] = describe(options());
  $('download-text').textContent = `${rest.join(' ')} ${kind} 다운로드`;
  $('download').disabled = impossible;
  if (focused) document.querySelector(`[data-key="${focused}"]`)?.focus();
}

const player = () => document.querySelector('.picture iframe');

function play() {
  const id = new URL(state.video.url).searchParams.get('v');
  $('play').before(make('iframe', {
    src: `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&playsinline=1&rel=0&hl=ko`,
    title: state.video.title,
    allow: 'autoplay; encrypted-media; fullscreen; picture-in-picture',
    referrerPolicy: 'strict-origin-when-cross-origin', // 이 값이 없으면 유튜브가 오류 153으로 재생을 막는다
  }));
  drawVideo();
  player().focus();
}

function clock(seconds) {
  const s = Math.round(seconds);
  const two = (n) => String(n).padStart(2, '0');
  const h = Math.floor(s / 3600);
  const m = Math.floor(s / 60) % 60;
  return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`;
}

function reset() {
  state.loading += 1; // 불러오던 영상의 답은 버린다
  state.video = null;
  state.busy = false;
  player()?.remove();
  $('login-needed').hidden = true;
  $('url-error').textContent = '';
  $('clear').hidden = !$('url').value;
  drawVideo();
}

function drawLoading({ percent, text }, seconds) {
  $('empty-text').textContent = seconds < 3 ? text : `${text} (${seconds}초)`;
  $('loading').setAttribute('aria-valuenow', percent);
  $('loading').firstElementChild.style.width = `${percent}%`;
}

async function watchLoading(key, turn) {
  const start = Date.now();
  let progress = { percent: 5, text: '유튜브에 연결하고 있습니다' };
  while (turn === state.loading && state.busy) {
    drawLoading(progress, Math.floor((Date.now() - start) / 1000));
    await new Promise((resolve) => { setTimeout(resolve, 300); });
    progress = (await api('GET', `info/${key}`).catch(() => null)) || progress;
  }
}

async function load() {
  reset();
  const turn = state.loading;
  const key = crypto.randomUUID();
  state.busy = true;
  watchLoading(key, turn);
  drawVideo();
  try {
    const video = await api('POST', 'info', { url: $('url').value, key });
    if (turn !== state.loading) return;
    state.video = video;
    if (video.qualities.length && !video.qualities.includes(state.quality)) [state.quality] = video.qualities;
  } catch (error) {
    if (turn !== state.loading) return;
    if (LOGIN_CODES.includes(error.code)) {
      $('notice-title').textContent = error.message;
      $('notice-text').textContent = {
        firefox: '파이어폭스의 유튜브 로그인이 풀렸거나, 그 계정으로 볼 수 없는 영상입니다. 파이어폭스에서 확인한 뒤 다시 연결해 보세요.',
        file: '연결된 계정으로도 볼 수 없습니다. 유튜브 계정을 다시 연결해 보세요.',
      }[state.login] || '유튜브 계정을 연결하면 다시 불러옵니다.';
      $('login-needed').hidden = false;
    } else {
      $('url-error').textContent = error.message;
    }
  }
  state.busy = false;
  drawVideo();
}

$('url-form').addEventListener('submit', (event) => { event.preventDefault(); load(); });
// 붙여넣거나 끌어다 놓으면 바로 불러온다. 직접 입력할 때는 Enter를 기다린다.
$('url').addEventListener('input', (event) => {
  if (['insertFromPaste', 'insertFromDrop'].includes(event.inputType)) load();
  else reset();
});
$('play').addEventListener('click', play);
$('clear').addEventListener('click', () => { $('url').value = ''; reset(); $('url').focus(); });
$('paste').addEventListener('click', async () => {
  try {
    $('url').value = (await api('POST', 'clipboard')).url;
  } catch (error) {
    $('url-error').textContent = error.message;
    return;
  }
  load();
});
$('download').addEventListener('click', () => act(async () => {
  const { url, title } = state.video;
  await api('POST', 'jobs', { url, title, ...options() });
}));

/* 대기열 */

let timer;
let asking = 0;

async function refresh() {
  clearTimeout(timer);
  const turn = ++asking;
  let wait = 5000;
  try {
    const { login, jobs } = await api('GET', 'jobs');
    if (turn !== asking) return;
    const before = state.login;
    Object.assign(state, { login, jobs });
    $('queue-error').textContent = '';
    drawAccount();
    drawQueue();
    if (login && $('login').open && login !== before) finishLogin();
    if ($('login').open) wait = 1000;
    if (jobs.some((j) => j.state === 'active' || j.state === 'waiting')) wait = 700;
  } catch (error) {
    if (turn !== asking) return;
    $('queue-error').textContent = error.message;
  }
  timer = setTimeout(refresh, wait);
}

async function act(work) {
  let message = '';
  try { await work(); } catch (error) { message = error.message; }
  await refresh();
  if (message) {
    $('queue-error').textContent = message;
  }
}

const rows = new Map();

function row(id) {
  const bar = make('div', { className: 'bar' });
  const track = make('div', { className: 'track' }, bar);
  track.setAttribute('role', 'progressbar');
  track.setAttribute('aria-label', '다운로드 진행률');
  const title = make('strong');
  const detail = make('span');
  const status = make('span');
  const extra = make('button', { type: 'button', className: 'soft' });
  const remove = make('button', { type: 'button', className: 'bare', onclick: () => act(() => api('DELETE', `jobs/${id}`)) }, icon('close'));
  const node = make('li', {},
    make('div', { className: 'row' }, make('div', { className: 'what' }, title, detail), remove),
    track, make('div', { className: 'state' }, status, extra));
  return { node, bar, track, title, detail, status, extra, remove };
}

function drawQueue() {
  const of = (s) => state.jobs.filter((j) => j.state === s);
  const waiting = of('waiting');
  const order = [...of('active'), ...waiting, ...of('failed'), ...of('done')];
  $('no-jobs').hidden = order.length > 0;
  $('clear-done').hidden = !of('done').length;
  const counts = [['active', '진행 중'], ['waiting', '대기'], ['failed', '실패'], ['done', '완료']]
    .filter(([s]) => of(s).length).map(([s, text]) => `${text} ${of(s).length}`).join(' · ');
  if ($('counts').textContent !== counts) $('counts').textContent = counts;

  for (const id of rows.keys()) {
    if (!order.some((j) => j.id === id)) { rows.get(id).node.remove(); rows.delete(id); }
  }
  order.forEach((job, index) => {
    if (!rows.has(job.id)) rows.set(job.id, row(job.id));
    const r = rows.get(job.id);
    const turn = waiting.indexOf(job) + 1;
    r.node.className = `job ${job.state}`;
    r.track.hidden = job.state !== 'active';
    r.bar.style.width = `${job.percent}%`;
    r.track.setAttribute('aria-valuenow', job.percent);
    r.title.textContent = r.title.title = job.title;
    r.detail.textContent = [...describe(job), ...(job.error ? [job.error] : [])].join(' · ');
    r.status.textContent = { active: job.converting ? '변환 중' : `받는 중 ${job.percent}%`, waiting: `대기 ${turn}번째`, failed: '받지 못했습니다', done: '완료' }[job.state];
    const [text, run] = {
      waiting: turn > 1 ? ['먼저 받기', () => act(() => api('POST', `jobs/${job.id}/first`))] : [],
      failed: ['다시 시도', () => act(() => api('POST', `jobs/${job.id}/retry`))],
      done: ['폴더 열기', () => act(() => api('POST', `jobs/${job.id}/reveal`))],
    }[job.state] || [];
    r.extra.hidden = !text;
    r.extra.textContent = text || '';
    r.extra.onclick = run || null;
    r.remove.title = job.state === 'done' || job.state === 'failed' ? '목록에서 지우기' : '취소';
    r.remove.setAttribute('aria-label', `${job.title} ${r.remove.title}`);
    if ($('jobs').children[index] !== r.node) $('jobs').insertBefore(r.node, $('jobs').children[index] || null);
  });
}

$('clear-done').addEventListener('click', () => act(() => api('POST', 'jobs/clear-done')));

/* 로그인 */

function drawAccount() {
  $('login-text').textContent = state.login ? '연결 해제' : '로그인';
  $('login-button').title = { firefox: '파이어폭스 로그인 사용 중', file: '유튜브 계정 연결됨' }[state.login] || '로그인하지 않음';
}

const GUIDE = $('login-guide').textContent;

function openLogin() {
  $('login-form').reset();
  $('login-guide').textContent = GUIDE;
  $('login-error').textContent = '';
  $('login-window').hidden = !state.window;
  $('login-others').open = !state.window;
  $('login').showModal();
}

async function connect(request) {
  $('login-error').textContent = '';
  $('login-firefox').disabled = true;
  try {
    await request();
  } catch (error) {
    $('login-error').textContent = error.message;
  } finally {
    $('login-firefox').disabled = false;
    $('cookie-file').value = ''; // 같은 파일을 다시 골라도 알 수 있게 비운다
  }
  await refresh();
}

function finishLogin() {
  $('login').close();
  if (!$('login-needed').hidden) load();
}

$('login-button').addEventListener('click', () => (state.login ? act(() => api('DELETE', 'login')) : openLogin()));
$('notice-login').addEventListener('click', openLogin);
$('login-cancel').addEventListener('click', () => $('login').close());
$('login-form').addEventListener('submit', (event) => {
  event.preventDefault();
  if (!state.window) return;
  $('login-guide').textContent = '새로 열린 창에서 로그인해 주세요. 로그인이 끝나면 저절로 연결됩니다.';
  connect(() => api('POST', 'login/window'));
});
$('login-firefox').addEventListener('click', () => connect(() => api('POST', 'login/firefox')));
$('cookie-file').addEventListener('change', (event) => {
  const file = event.target.files[0];
  if (file) connect(() => api('PUT', 'login', file, true));
});

/* 프로그램 */

$('install').addEventListener('click', async () => {
  const button = $('install');
  button.disabled = true;
  try {
    await api('POST', 'shortcut');
    $('install-text').textContent = '만들었습니다';
  } catch (error) {
    button.disabled = false;
    $('url-error').textContent = error.message;
  }
});

function drawOutput(path) {
  $('output').textContent = `저장 위치: ${path}`;
}

$('change-folder').addEventListener('click', async () => {
  $('change-folder').disabled = true;
  await act(async () => drawOutput((await api('POST', 'folder')).output));
  $('change-folder').disabled = false;
});

// 화면을 닫으면 프로그램도 곧 끝난다. 받는 중인 항목이 있으면 다 받은 뒤에 끝난다.
window.addEventListener('pagehide', () => {
  fetch('api/leaving', { method: 'POST', headers: { 'X-Downloader': '1' }, keepalive: true }).catch(() => {});
});
window.addEventListener('pageshow', (event) => { if (event.persisted) refresh(); });

const BARS = [18, 34, 52, 30, 64, 82, 46, 70, 38, 56, 88, 60, 34, 74, 50, 28, 62, 42, 22, 36, 16];
$('wave').append(...BARS.map((height, index) => {
  const bar = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  const size = { x: 60 + index * 29, y: 125 - height, width: 13, height: 2 * height, rx: 6.5 };
  for (const [name, value] of Object.entries(size)) bar.setAttribute(name, value);
  if (index < 9) bar.setAttribute('class', 'played');
  return bar;
}));

drawVideo();
drawAccount();
refresh();
api('GET', 'app').then((about) => {
  state.window = about.window;
  $('install').hidden = !about.shortcut;
  $('change-folder').hidden = !about.window; // 브라우저로 열었을 때는 폴더를 고르는 창이 없다
  drawOutput(about.output);
}).catch(() => {});
