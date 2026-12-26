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
const LOGIN_CODES = ['age', 'bot', 'login'];

const qualityLabel = (q) => (q === 2160 ? '2160p (4K)' : `${q}p`);
const formatLabel = (f) => [...CONTAINERS, ...AUDIO_FORMATS].find(([id]) => id === f)[1];

const state = {
  video: null,
  mode: 'video', quality: 1080, container: 'mp4', audio: 'mp3', bitrate: 320,
  connected: false, jobs: [], loading: 0,
};
// 이 화면에서 시작한 항목은 완료되면 바로 내려받는다.
const mine = new Set();

async function api(method, path, body, raw = false) {
  const headers = { 'X-Downloader': '1' };
  if (body !== undefined && !raw) headers['Content-Type'] = 'application/json';
  let response;
  try {
    response = await fetch(`api/${path}`, { method, headers, body: raw || body === undefined ? body : JSON.stringify(body) });
  } catch {
    throw new Error('서버에 연결하지 못했습니다. Codespace가 실행 중인지 확인해 주세요.');
  }
  const isJson = (response.headers.get('content-type') || '').includes('json');
  const data = isJson ? await response.json() : null;
  // 로그인이 풀리면 Codespaces가 JSON 대신 로그인 페이지를 보낸다.
  if (response.ok && !isJson) throw new Error('Codespace와 연결이 끊겼습니다. 페이지를 새로 고쳐 주세요.');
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

/* 영상과 옵션 */

function chips(label, options, selected, pick) {
  const group = make('div', {}, make('div', { className: 'group-label', textContent: label }));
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
  $('video').hidden = !video;
  if (!video) return;
  const focused = document.activeElement?.dataset?.key;
  const isVideo = state.mode === 'video';

  $('title').textContent = video.title;
  $('meta').textContent = [video.channel, video.duration && `길이 ${clock(video.duration)}`].filter(Boolean).join(' · ');
  if ($('thumbnail').getAttribute('src') !== video.thumbnail) $('thumbnail').src = video.thumbnail;
  $('thumbnail').hidden = !isVideo || !video.thumbnail;
  $('wave').toggleAttribute('hidden', isVideo);

  $('modes').replaceChildren(...[['video', '영상'], ['audio', '음원']].map(([id, text]) => {
    const button = make('button', { type: 'button', textContent: text, onclick: () => { state.mode = id; drawVideo(); } });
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
  $('download').textContent = `${rest.join(' ')} ${kind} 다운로드`;
  $('download').disabled = impossible;
  if (focused) document.querySelector(`[data-key="${focused}"]`)?.focus();
}

function clock(seconds) {
  const s = Math.round(seconds);
  const two = (n) => String(n).padStart(2, '0');
  const h = Math.floor(s / 3600);
  const m = Math.floor(s / 60) % 60;
  return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`;
}

async function load() {
  const turn = ++state.loading;
  state.video = null;
  drawVideo();
  $('login-needed').hidden = true;
  $('url-error').textContent = '';
  $('load').disabled = true;
  $('load').textContent = '불러오는 중';
  try {
    const video = await api('POST', 'info', { url: $('url').value });
    if (turn !== state.loading) return;
    state.video = video;
    if (video.qualities.length && !video.qualities.includes(state.quality)) [state.quality] = video.qualities;
    drawVideo();
  } catch (error) {
    if (turn !== state.loading) return;
    if (LOGIN_CODES.includes(error.code)) {
      $('notice-title').textContent = error.message;
      $('notice-text').textContent = state.connected
        ? '연결된 계정으로도 볼 수 없습니다. 쿠키 파일을 새로 내보내 다시 연결해 보세요.'
        : '유튜브 계정을 연결한 뒤 다시 시도합니다.';
      $('login-needed').hidden = false;
    } else {
      $('url-error').textContent = error.message;
    }
  } finally {
    if (turn === state.loading) {
      $('load').disabled = false;
      $('load').textContent = '불러오기';
    }
  }
}

$('url-form').addEventListener('submit', (event) => { event.preventDefault(); load(); });
$('url').addEventListener('input', () => { $('url-error').textContent = ''; });
$('download').addEventListener('click', () => act(async () => {
  const { url, title } = state.video;
  const job = await api('POST', 'jobs', { url, title, ...options() });
  mine.add(job.id);
}));

/* 대기열 */

let timer;
let asking = 0;

async function refresh() {
  clearTimeout(timer);
  const turn = ++asking;
  let wait = 5000;
  try {
    const { connected, jobs } = await api('GET', 'jobs');
    if (turn !== asking) return;
    Object.assign(state, { connected, jobs });
    $('queue-error').textContent = '';
    drawAccount();
    drawQueue();
    for (const job of jobs) if (job.state === 'done' && mine.delete(job.id)) save(job);
    if (jobs.some((j) => j.state === 'active' || j.state === 'waiting')) wait = 700;
  } catch (error) {
    if (turn !== asking) return;
    $('queue').hidden = false;
    $('queue-error').textContent = error.message;
  }
  timer = setTimeout(refresh, wait);
}

async function act(work) {
  let message = '';
  try { await work(); } catch (error) { message = error.message; }
  await refresh();
  if (message) {
    $('queue').hidden = false;
    $('queue-error').textContent = message;
  }
}

function save(job) {
  const link = make('a', { href: `api/jobs/${job.id}/file`, download: '' });
  document.body.append(link);
  link.click();
  link.remove();
}

const rows = new Map();

function row(id) {
  const bar = make('div', { className: 'bar' });
  bar.setAttribute('role', 'progressbar');
  bar.setAttribute('aria-label', '다운로드 진행률');
  const title = make('strong');
  const detail = make('span');
  const status = make('div', { className: 'status' });
  const extra = make('button', { type: 'button', className: 'soft' });
  const remove = make('button', { type: 'button', onclick: () => act(() => api('DELETE', `jobs/${id}`)) });
  const node = make('li', {}, bar, make('div', { className: 'row' }, make('div', { className: 'what' }, title, detail), status, extra, remove));
  return { node, bar, title, detail, status, extra, remove };
}

function drawQueue() {
  const of = (s) => state.jobs.filter((j) => j.state === s);
  const waiting = of('waiting');
  const order = [...of('active'), ...waiting, ...of('failed'), ...of('done')];
  $('queue').hidden = !order.length;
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
    const percent = job.state === 'failed' ? 0 : job.percent;
    r.bar.style.width = `${percent}%`;
    r.bar.setAttribute('aria-valuenow', percent);
    r.title.textContent = job.title;
    r.detail.textContent = [...describe(job), ...(job.error ? [job.error] : [])].join(' · ');
    r.status.textContent = { active: job.converting ? '변환 중' : `${job.percent}%`, waiting: `대기 ${turn}번째`, failed: '실패', done: '완료' }[job.state];
    const [text, run] = {
      waiting: turn > 1 ? ['먼저 받기', () => act(() => api('POST', `jobs/${job.id}/first`))] : [],
      failed: ['다시 시도', () => act(async () => { await api('POST', `jobs/${job.id}/retry`); mine.add(job.id); })],
      done: ['저장', () => save(job)],
    }[job.state] || [];
    r.extra.hidden = !text;
    r.extra.textContent = text || '';
    r.extra.onclick = run || null;
    r.remove.textContent = job.state === 'done' || job.state === 'failed' ? '지우기' : '취소';
    if ($('jobs').children[index] !== r.node) $('jobs').insertBefore(r.node, $('jobs').children[index] || null);
  });
}

$('clear-done').addEventListener('click', () => act(() => api('POST', 'jobs/clear-done')));

/* 로그인 */

function drawAccount() {
  $('login-text').textContent = state.connected ? '유튜브 계정 연결됨' : '로그인하지 않음';
  $('login-button').textContent = state.connected ? '연결 해제' : '유튜브 로그인';
}

function openLogin() {
  $('login-form').reset();
  $('cookie-name').textContent = '쿠키 파일 선택';
  $('login-error').textContent = '';
  $('login').showModal();
}

$('login-button').addEventListener('click', () => (state.connected ? act(() => api('DELETE', 'login')) : openLogin()));
$('notice-login').addEventListener('click', openLogin);
$('login-cancel').addEventListener('click', () => $('login').close());
$('cookie-file').addEventListener('change', (event) => {
  $('cookie-name').textContent = event.target.files[0]?.name || '쿠키 파일 선택';
  $('login-error').textContent = '';
});
$('login-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const file = $('cookie-file').files[0];
  if (!file) { $('login-error').textContent = '쿠키 파일을 먼저 골라 주세요.'; return; }
  try {
    await api('PUT', 'login', file, true);
  } catch (error) {
    $('login-error').textContent = error.message;
    return;
  }
  $('login').close();
  await refresh();
  if (!$('login-needed').hidden) load();
});

/* 바로가기 아이콘 */

// 크롬과 엣지는 설치할 수 있을 때 이 이벤트를 보낸다. 다른 브라우저에서는 직접 만드는 방법을 안내한다.
let installPrompt = null;

function installSteps() {
  const ua = navigator.userAgent;
  if (/iPhone|iPad/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) {
    return ['공유 버튼을 누릅니다.', '\'홈 화면에 추가\'를 고릅니다.', '\'추가\'를 누릅니다.'];
  }
  if (/Android/.test(ua)) return ['브라우저의 메뉴 버튼을 누릅니다.', '\'홈 화면에 추가\' 또는 \'앱 설치\'를 고릅니다.'];
  if (/Macintosh/.test(ua) && /Safari/.test(ua) && !/Chrome|Edg|Firefox/.test(ua)) return ['화면 위 메뉴에서 \'파일\'을 누릅니다.', '\'Dock에 추가\'를 고릅니다.'];
  if (/Firefox/.test(ua)) return ['크롬이나 엣지에서 이 페이지를 엽니다.', '\'바로가기 아이콘 만들기\'를 다시 누릅니다.'];
  return ['주소창 오른쪽의 설치 아이콘을 누릅니다.', '보이지 않으면 브라우저 메뉴에서 \'앱 설치\' 또는 \'바로가기 만들기\'를 고릅니다.'];
}

const installed = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
$('install').hidden = installed;

window.addEventListener('beforeinstallprompt', (event) => {
  event.preventDefault();
  installPrompt = event;
  $('install').hidden = false;
});
window.addEventListener('appinstalled', () => {
  installPrompt = null;
  $('install').hidden = true;
});
$('install').addEventListener('click', () => {
  if (installPrompt) {
    installPrompt.prompt();
    installPrompt = null; // 한 번만 쓸 수 있다
    return;
  }
  $('install-how').textContent = '이 브라우저에서는 다음 순서로 만들 수 있습니다.';
  $('install-steps').replaceChildren(...installSteps().map((textContent) => make('li', { textContent })));
  $('install-help').showModal();
});

navigator.serviceWorker?.register('sw.js').catch(() => {}); // 없어도 다운로드에는 지장이 없다

drawAccount();
refresh();
