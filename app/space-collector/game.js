const canvas = document.getElementById('game');
const ctx = canvas.getContext('2d');
const scoreEl = document.getElementById('score');
const livesEl = document.getElementById('lives');
const levelEl = document.getElementById('level');
const overlay = document.getElementById('overlay');
const startBtn = document.getElementById('startBtn');

const W = canvas.width, H = canvas.height;
const keys = {};
let ship, stars, rocks, score, lives, spawn, last, level, speedUp;
let state = 'start'; // 'start' | 'play' | 'pause' | 'over'
let raf = null;

const CODE_MAP = { KeyW: 'w', KeyA: 'a', KeyS: 's', KeyD: 'd', ArrowUp: 'arrowup', ArrowDown: 'arrowdown', ArrowLeft: 'arrowleft', ArrowRight: 'arrowright', Space: ' ', Enter: 'enter' };

addEventListener('keydown', e => {
  const k = CODE_MAP[e.code] || e.key.toLowerCase();
  keys[k] = true;
  if (['arrowup', 'arrowdown', 'arrowleft', 'arrowright', ' '].includes(k)) e.preventDefault();

  if (k === ' ' && !e.repeat) {
    if (state === 'play') pauseGame();
    else if (state === 'pause') resumeGame();
  }
  if (k === 'enter' && !e.repeat) {
    if (state === 'start' || state === 'over') newGame();
    else if (state === 'pause') resumeGame();
  }
});
addEventListener('keyup', e => {
  const k = CODE_MAP[e.code] || e.key.toLowerCase();
  keys[k] = false;
});
addEventListener('blur', () => {
  for (const k in keys) keys[k] = false;
  if (state === 'play') pauseGame();
});

function reset() {
  // присваиваем ГЛОБАЛЬНЫЕ переменные (объявлены выше через let)
  ship = { x: W / 2, y: H - 70, r: 14, speed: 5 };
  stars = []; rocks = []; score = 0; lives = 3; spawn = 0;
  level = 1; speedUp = 1; // уровень растёт каждые 10 очков, speedUp — множитель скорости астероидов
  updateHud();
}

function updateHud() {
  scoreEl.textContent = score;
  levelEl.textContent = level;
  livesEl.textContent = '❤'.repeat(Math.max(0, lives)) + '♡'.repeat(Math.max(0, 3 - lives));
}

function checkLevel() {
  const lv = Math.floor(score / 10) + 1; // каждые 10 очков — новый уровень
  if (lv === level) return;
  level = lv;
  speedUp = 1 + (level - 1) * 0.12; // +12% скорости астероидов за уровень
  updateHud();
}

function showOverlay(title, html, btnText) {
  overlay.querySelector('h1').textContent = title;
  overlay.querySelector('p').innerHTML = html;
  startBtn.textContent = btnText;
  overlay.classList.remove('hidden');
}

function hideOverlay() {
  overlay.classList.add('hidden');
}

function spawnStar() {
  stars.push({ x: 30 + Math.random() * (W - 60), y: -20, r: 8, vy: 1.6 + Math.random() * 1.4, a: Math.random() * 6 });
}

function spawnRock() {
  const r = 14 + Math.random() * 22;
  rocks.push({ x: 20 + Math.random() * (W - 40), y: -r, r, vy: 2 + Math.random() * 2.2, rot: Math.random() * 6, vr: (Math.random() - .5) * .08, shape: Array.from({ length: 9 }, () => 0.75 + Math.random() * 0.25) });
}

function newGame() {
  if (raf) cancelAnimationFrame(raf);
  reset();
  state = 'play';
  hideOverlay();
  last = performance.now();
  raf = requestAnimationFrame(loop);
}

function pauseGame() {
  if (state !== 'play') return;
  state = 'pause';
  if (raf) cancelAnimationFrame(raf);
  raf = null;
  showOverlay('Пауза', `Счёт: <b>${score}</b> · уровень: <b>${level}</b><br>Пробел или Enter — продолжить`, 'Продолжить');
}

function resumeGame() {
  if (state !== 'pause') return;
  state = 'play';
  hideOverlay();
  last = performance.now();
  raf = requestAnimationFrame(loop);
}

function gameOver() {
  state = 'over';
  if (raf) cancelAnimationFrame(raf);
  raf = null;
  showOverlay('Игра окончена', `Ваш счёт: <b>${score}</b> · уровень: <b>${level}</b><br>Нажмите Enter или кнопку, чтобы сыграть снова`, 'Играть снова');
}

startBtn.addEventListener('click', () => {
  if (state === 'pause') resumeGame();
  else newGame();
});

function update(dt) {
  const step = ship.speed * dt * 60; // скорость в пикселях за кадр при 60 fps
  if (keys.arrowleft || keys.a) ship.x -= step;
  if (keys.arrowright || keys.d) ship.x += step;
  if (keys.arrowup || keys.w) ship.y -= step;
  if (keys.arrowdown || keys.s) ship.y += step;
  ship.x = Math.max(ship.r, Math.min(W - ship.r, ship.x));
  ship.y = Math.max(ship.r, Math.min(H - ship.r, ship.y));

  spawn += dt;
  if (spawn > 0.45) {
    spawn = 0;
    Math.random() < 0.55 ? spawnStar() : spawnRock();
  }

  for (let i = stars.length - 1; i >= 0; i--) {
    const s = stars[i];
    s.y += s.vy * dt * 60; s.a += 0.05;
    if (s.y > H + 20) { stars.splice(i, 1); continue; }
    if (Math.hypot(s.x - ship.x, s.y - ship.y) < s.r + ship.r) {
      stars.splice(i, 1); score += 10; checkLevel(); updateHud();
    }
  }

  for (let i = rocks.length - 1; i >= 0; i--) {
    const o = rocks[i];
    o.y += o.vy * speedUp * dt * 60; o.rot += o.vr;
    if (o.y > H + o.r + 20) { rocks.splice(i, 1); continue; }
    if (Math.hypot(o.x - ship.x, o.y - ship.y) < o.r + ship.r - 4) {
      rocks.splice(i, 1); lives--; updateHud();
      if (lives <= 0) { gameOver(); return; }
    }
  }
}

function draw() {
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = '#05070f';
  ctx.fillRect(0, 0, W, H);

  // звёзды-награды
  for (const s of stars) {
    ctx.save();
    ctx.translate(s.x, s.y);
    ctx.rotate(s.a);
    ctx.fillStyle = '#ffd75e';
    ctx.shadowColor = '#ffb818';
    ctx.shadowBlur = 16;
    ctx.beginPath();
    for (let i = 0; i < 10; i++) {
      const rad = i % 2 ? s.r * 0.45 : s.r;
      const ang = (Math.PI / 5) * i - Math.PI / 2;
      ctx.lineTo(Math.cos(ang) * rad, Math.sin(ang) * rad);
    }
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  // астероиды
  for (const o of rocks) {
    ctx.save();
    ctx.translate(o.x, o.y);
    ctx.rotate(o.rot);
    ctx.fillStyle = '#6b7280';
    ctx.strokeStyle = '#9aa4b8';
    ctx.lineWidth = 2;
    ctx.beginPath();
    for (let i = 0; i < 9; i++) {
      const rad = o.r * o.shape[i];
      const ang = (Math.PI * 2 / 9) * i;
      ctx.lineTo(Math.cos(ang) * rad, Math.sin(ang) * rad);
    }
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  }

  // корабль
  ctx.save();
  ctx.translate(ship.x, ship.y);
  ctx.shadowColor = '#5fb8f0';
  ctx.shadowBlur = 18;
  ctx.fillStyle = '#a8e6ff';
  ctx.beginPath();
  ctx.moveTo(0, -ship.r - 6);
  ctx.lineTo(ship.r, ship.r);
  ctx.lineTo(0, ship.r * 0.5);
  ctx.lineTo(-ship.r, ship.r);
  ctx.closePath();
  ctx.fill();
  ctx.shadowBlur = 0;
  ctx.fillStyle = '#ff8a3d';
  ctx.beginPath();
  ctx.moveTo(-5, ship.r * 0.6);
  ctx.lineTo(5, ship.r * 0.6);
  ctx.lineTo(0, ship.r + 10 + Math.random() * 6);
  ctx.closePath();
  ctx.fill();
  ctx.restore();
}

function loop(now) {
  if (state !== 'play') return;
  const dt = Math.min((now - last) / 1000, 0.05);
  last = now;
  update(dt);
  draw();
  if (state === 'play') raf = requestAnimationFrame(loop);
}

// ---------- стартовый экран ----------
reset();
state = 'start';
showOverlay(
  'Космический сборщик',
  'Стрелки или WASD — управление кораблём.<br>Собирай звёзды, уклоняйся от астероидов.<br>Каждые 10 очков — новый уровень: астероиды летят быстрее.<br><br><small>Пробел — пауза, Enter — старт/перезапуск</small>',
  'Начать игру'
);
draw();
