'use strict';
const select = selector => document.querySelector(selector);
const file = select('input[type=file]');
const video = select('video');
const statusLine = select('output');
const start = select('#start');
const jump = select('#seek');
const resume = select('#resume');
const av = select('#av');
const report = select('pre');
let url, run = 0, phase, since, previous, saved, result;

function reset(text) {
  run++;
  phase = 'idle';
  for (const control of [start, jump, resume, av]) control.disabled = true;
  av.checked = false;
  report.textContent = '';
  statusLine.textContent = text;
  video.pause();
  video.removeAttribute('src');
  video.load();
  if (url) URL.revokeObjectURL(url);
  url = undefined;
}

function fail() {
  reset('未完成。请记录失败原因并重新选择样本。');
}

file.onchange = async () => {
  const [clip] = file.files;
  reset('只支持已获授权的本地 MP4 或 WebM 单文件');
  file.value = '';
  const id = run;
  if (!clip) return;
  const header = new Uint8Array(await clip.slice(0, 12).arrayBuffer());
  if (run !== id) return;
  const mp4 = clip.type === 'video/mp4' && String.fromCharCode(...header.slice(4, 8)) === 'ftyp';
  const webm = clip.type === 'video/webm' && header.slice(0, 4).join() === '26,69,223,163';
  if (!mp4 && !webm) return;
  url = URL.createObjectURL(clip);
  phase = 'load';
  video.src = url;
};
video.onerror = () => { if (phase !== 'idle') fail(); };
video.onloadedmetadata = () => {
  if (phase !== 'load') return;
  if (!Number.isFinite(video.duration) || video.duration <= 0 || !video.videoWidth) return fail();
  statusLine.textContent = '播放至少 30 秒，短片需播完。请保持页面在前台。';
  start.disabled = false;
};

start.onclick = () => {
  start.disabled = true;
  result = { browserOnly: true, duration: video.duration };
  phase = 'starting';
  video.play().catch(fail);
};
video.onplaying = () => {
  if (phase !== 'starting') return;
  since = performance.now();
  previous = 0;
  saved = 0;
  phase = 'watching';
};
for (const event of ['waiting', 'seeking', 'pause', 'ratechange']) {
  video.addEventListener(event, () => {
    if (phase === 'watching' && !video.ended) fail();
  });
}
document.onvisibilitychange = () => {
  if (document.hidden && phase === 'watching') fail();
};
function checkPlayback() {
  if (phase !== 'watching') return;
  const t = video.currentTime;
  const elapsed = (performance.now() - since) / 1000;
  if (t < previous || t - previous > 1.5 || video.playbackRate !== 1 || video.muted) return fail();
  previous = t;
  if (t <= Math.min(30, video.duration) * 0.65) saved = t;
  statusLine.textContent = '连续播放 ' + t.toFixed(1) + ' 秒';
  const short = video.duration < 30;
  if (short ? !video.ended : t < 30) return;
  if (elapsed + 0.25 < t) return fail();
  phase = 'watched';
  video.pause();
  result.seconds = t;
  result.ended = video.ended;
  if (!saved) return fail();
  result.saved = saved;
  jump.disabled = false;
  statusLine.textContent = '连续播放完成。请测试异位跳转。';
}
video.ontimeupdate = checkPlayback;
video.onended = checkPlayback;

// 先跳到另一位置，随后重载同一个原片并恢复到此前记录的片中位置。
async function seekTo(target, reload) {
  const id = run;
  const tolerance = Math.min(0.25, saved / 5);
  function wait(event) {
    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(Error('timeout')), 8000);
      video.addEventListener(event, () => {
        clearTimeout(timeout);
        if (id === run) resolve();
        else reject(Error('reset'));
      }, { once: true });
    });
  }
  try {
    if (reload) {
      const ready = wait('loadedmetadata');
      video.load();
      await ready;
    }
    const moved = wait('seeked');
    video.currentTime = target;
    await moved;
    if (Math.abs(video.currentTime - target) > tolerance) throw Error('position');
    await video.play();
    const from = video.currentTime;
    await wait('timeupdate');
    if (video.currentTime <= from) await wait('timeupdate');
    if (video.currentTime <= from) throw Error('stalled');
    video.pause();
    if (id !== run) return;
    if (!reload) {
      result.seek = true;
      resume.disabled = false;
      statusLine.textContent = '跳转后已继续播放。请测试重新加载和恢复。';
    } else {
      result.resume = true;
      av.disabled = false;
      statusLine.textContent = '恢复后已继续播放。请核对音画。';
    }
  } catch {
    if (id === run) fail();
  }
}
jump.onclick = () => {
  jump.disabled = true;
  seekTo(saved / 3, false);
};
resume.onclick = () => {
  resume.disabled = true;
  seekTo(saved, true);
};
av.onchange = () => {
  report.textContent = JSON.stringify({ ...result, audioVideoConfirmed: av.checked }, null, 2);
};
