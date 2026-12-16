// 云端 Chromium 控制样本回归。只接受事先生成的测试图和音调，不用于平台实播计数。
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const origin = 'http://localhost/';
const { join } = require('node:path');

async function main() {
  const [, , shortClip, longClip] = process.argv;
  if (!shortClip || !longClip) throw Error('需要短片和长片两个本地控制样本');
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || '/usr/bin/chromium' });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(12000);
    let outbound = 0;
    // 只在浏览器测试进程中提供两个静态文件，无需起监听服务。
    await page.route(/^https?:/, route => {
      for (const name of ['probe.html', 'probe.js']) {
        if (route.request().url() === origin + name) return route.fulfill({ path: join(__dirname, name) });
      }
      outbound++;
      return route.abort();
    });
    await page.goto(origin + 'probe.html');
    const file = page.locator('input[type=file]');
    await file.setInputFiles({ name: 'invalid.mp4', mimeType: 'video/mp4', buffer: Buffer.from('#EXTM3U') });
    assert.ok(await page.locator('#start').isDisabled());
    await file.setInputFiles(shortClip);
    await page.click('#start');
    await page.waitForFunction(() => document.querySelector('video').currentTime > 0.6);
    await page.locator('video').evaluate(v => v.pause());
    await page.waitForFunction(() => document.querySelector('output').textContent.includes('未完成'));
    assert.ok(await page.locator('#seek').isDisabled());
    for (const [clip, short] of [[shortClip, true], [longClip, false]]) {
      await page.reload();
      await file.setInputFiles(clip);
      await page.evaluate(() => {
        const v = document.querySelector('video');
        const ctx = new AudioContext();
        const signal = ctx.createAnalyser();
        ctx.createMediaElementSource(v).connect(signal).connect(ctx.destination);
        document.querySelector('#start').addEventListener('click', () => ctx.resume());
        const frame = document.createElement('canvas').getContext('2d');
        const pixels = new Set();
        const audio = new Uint8Array(signal.fftSize);
        window.control = { audible: 0, frames: 0 };
        v.addEventListener('timeupdate', () => {
          if (v.paused) return;
          signal.getByteTimeDomainData(audio);
          if (audio.some(x => Math.abs(x - 128) > 3)) window.control.audible++;
          frame.drawImage(v, 0, 0, 16, 9);
          pixels.add(frame.getImageData(0, 0, 16, 9).data.join(','));
          window.control.frames = pixels.size;
        });
      });
      await page.click('#start');
      await page.waitForFunction(() => !document.querySelector('#seek').disabled, null, { timeout: 40000 });
      const signals = await page.evaluate(() => window.control);
      assert.ok(signals.audible >= 3 && signals.frames >= 3);
      await page.click('#seek');
      await page.click('#resume');
      await page.check('#av');
      const record = JSON.parse(await page.locator('pre').textContent());
      assert.ok(record.browserOnly && record.seek && record.resume && record.audioVideoConfirmed);
      assert.ok(short ? record.ended && record.duration < 30 : record.seconds >= 30);
      assert.equal(outbound, 0);
      console.log(JSON.stringify({ chromium: browser.version(), short, signals, record, outbound }));
    }
  } finally {
    await browser.close();
  }
}
main().catch(err => { console.error(err); process.exitCode = 1; });
