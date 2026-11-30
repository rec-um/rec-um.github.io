// The cubes on the home page. They burst out, then come together to spell a word.
// Move the mouse through them to push them away, or tap to scatter them.
// Drawn on a plain canvas, with no libraries. They stop when off screen.
(() => {
  const canvas = document.querySelector("canvas[data-word]");
  const ctx = canvas?.getContext("2d");
  if (!ctx) return;

  const title = canvas.parentElement.querySelector("h1");

  const LETTERS = {
    R: ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    E: ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    C: [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    4: ["#...#", "#...#", "#...#", "#####", "....#", "....#", "....#"],
    0: [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
  };
  const COLOURS = [
    [255, 107, 107], [78, 205, 196], [255, 230, 109], [168, 230, 207], [199, 206, 234],
    [255, 160, 122], [133, 193, 226], [84, 160, 255], [254, 202, 87], [248, 165, 194],
  ];
  const RED = [226, 12, 20];
  const FACES = [
    [[0, 0, 1], [4, 5, 6, 7]], [[0, 0, -1], [1, 0, 3, 2]], [[1, 0, 0], [5, 1, 2, 6]],
    [[-1, 0, 0], [0, 4, 7, 3]], [[0, 1, 0], [7, 6, 2, 3]], [[0, -1, 0], [0, 1, 5, 4]],
  ];
  const CORNERS = [[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]];
  const LIGHT = [-0.36, -0.62, 0.7];
  const CAMERA = 26;
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const spread = (n) => (Math.random() - 0.5) * n;

  // Where each cube belongs: y goes down the screen, z comes towards you.
  const cubes = [];
  const word = [...canvas.dataset.word];
  const wide = word.length * 6 - 1;
  word.forEach((letter, n) => LETTERS[letter].forEach((row, y) => [...row].forEach((dot, x) => {
    if (dot === "#") cubes.push({ home: [n * 6 + x - (wide - 1) / 2, y - 3, 0], size: 0.45 });
  })));
  // A few cubes float freely around the word.
  for (let i = 0; i < 16; i++) {
    const side = i % 2 ? 1 : -1;
    cubes.push({ home: [side * (3 + Math.random() * 11), spread(17), -3 - Math.random() * 9], size: 0.3 + Math.random() * 0.4, free: true });
  }
  cubes.forEach((cube, i) => {
    cube.at = still ? [...cube.home] : [spread(1), spread(1), spread(1)];
    cube.speed = [spread(34), spread(24), spread(22)];
    cube.turn = still && !cube.free ? [0, 0, 0] : [spread(6), spread(6), spread(6)];
    cube.spin = [spread(1), spread(1), spread(1)];
    cube.colour = COLOURS[i % COLOURS.length];
    cube.wait = cube.free ? 0.5 : 0.8 + ((cube.home[0] + wide / 2) / wide) * 0.9 + Math.random() * 0.3;
    cube.red = still && !cube.free ? 1 : 0;
  });

  let width, height, scale, middleX, middleY;
  let frame = 0, last = 0, visible = false;
  // At rest the word is turned slightly, so you can see it is 3D.
  const REST = [0.2, -0.3];
  let [tiltX, tiltY] = REST;
  let mouse = null;

  function resize() {
    const ratio = Math.min(devicePixelRatio, 2);
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    // Fit the word into the space between the menu and the title, whatever the screen size.
    // The turned word is about 10 cubes tall, so this leaves a gap above and below it.
    const top = canvas.getBoundingClientRect().top;
    const menu = document.querySelector(".site-header");
    const from = menu.offsetTop + menu.offsetHeight;
    const to = title.getBoundingClientRect().top - top;
    scale = Math.max(1, Math.min((width * 0.82) / wide, (to - from) / 10, 62));
    middleX = width / 2;
    middleY = (from + to) / 2;
    canvas.style.setProperty("--title", `${to}px`);
    if (!frame) draw();
  }

  function rotate([x, y, z], [a, b, c]) {
    let s = Math.sin(a), k = Math.cos(a);
    [y, z] = [y * k - z * s, y * s + z * k];
    s = Math.sin(b); k = Math.cos(b);
    [x, z] = [x * k + z * s, z * k - x * s];
    s = Math.sin(c); k = Math.cos(c);
    return [x * k - y * s, x * s + y * k, z];
  }

  function move(dt) {
    const ease = 1 - Math.exp(-4 * dt);
    tiltY += ((mouse ? (mouse.x / width - 0.5) * 0.8 : REST[1]) - tiltY) * ease;
    tiltX += ((mouse ? (0.5 - mouse.y / height) * 0.5 : REST[0]) - tiltX) * ease;
    const push = mouse && [(mouse.x - middleX) / scale, (mouse.y - middleY) / scale];

    for (const cube of cubes) {
      cube.wait -= dt;
      const settling = cube.wait <= 0;
      const pull = settling ? (cube.free ? 4 : 38) : 0;
      const drag = Math.exp(-(settling ? (cube.free ? 2 : 7.5) : 1.6) * dt);
      let away = 0;
      for (let i = 0; i < 3; i++) {
        const gap = cube.home[i] - cube.at[i];
        away += gap * gap;
        cube.speed[i] = (cube.speed[i] + gap * pull * dt) * drag;
        cube.at[i] += cube.speed[i] * dt;
      }
      if (push && !cube.free && settling) {
        const x = cube.at[0] - push[0], y = cube.at[1] - push[1];
        const force = Math.max(0, 1 - Math.hypot(x, y) / 2.4) * 110 * dt;
        cube.speed[0] += x * force;
        cube.speed[1] += y * force;
        cube.speed[2] += force * 2;
      }
      const placed = !cube.free && settling ? Math.max(0, 1 - Math.sqrt(away) / 2.5) : 0;
      cube.red += (placed - cube.red) * (1 - Math.exp(-5 * dt));
      for (let i = 0; i < 3; i++) {
        cube.turn[i] += cube.spin[i] * dt * (cube.free ? 0.5 : settling ? 0 : 4);
        if (!cube.free && settling) cube.turn[i] *= Math.exp(-5 * placed * dt);
      }
    }
  }

  function draw() {
    ctx.clearRect(0, 0, width, height);
    const tilt = [tiltX, tiltY, 0];
    const placed = cubes.map((cube) => ({ cube, at: rotate(cube.at, tilt) })).sort((a, b) => a.at[2] - b.at[2]);
    for (const { cube, at } of placed) {
      if (at[2] > CAMERA - 4) continue;
      const points = CORNERS.map((corner) => {
        const p = rotate(rotate(corner.map((n) => n * cube.size), cube.turn), tilt);
        const depth = CAMERA / (CAMERA - at[2] - p[2]);
        return [middleX + (at[0] + p[0]) * depth * scale, middleY + (at[1] + p[1]) * depth * scale];
      });
      const fade = cube.free ? Math.max(0.25, 1 + at[2] / 14) : 1;
      const base = cube.colour.map((n, i) => n + (RED[i] - n) * cube.red);
      for (const [direction, face] of FACES) {
        const [a, b, c] = face.map((i) => points[i]);
        // Skip faces that point away from the viewer.
        if ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= 0) continue;
        const n = rotate(rotate(direction, cube.turn), tilt);
        const light = Math.max(0, n[0] * LIGHT[0] + n[1] * LIGHT[1] + n[2] * LIGHT[2]);
        const shade = (0.38 + 0.82 * light) * fade;
        ctx.fillStyle = `rgb(${base.map((v) => Math.min(255, v * shade) | 0).join()})`;
        ctx.beginPath();
        face.forEach((i, k) => (k ? ctx.lineTo(...points[i]) : ctx.moveTo(...points[i])));
        ctx.closePath();
        ctx.fill();
      }
    }
  }

  function tick(now) {
    move(last ? Math.min((now - last) / 1000, 1 / 30) : 0);
    last = now;
    draw();
    frame = requestAnimationFrame(tick);
  }
  function run() {
    cancelAnimationFrame(frame);
    frame = last = 0;
    if (visible && !document.hidden && !still) frame = requestAnimationFrame(tick);
  }

  // Also check again when the text changes size, such as when the font loads.
  const sizes = new ResizeObserver(resize);
  sizes.observe(canvas);
  sizes.observe(title.parentElement);
  resize();
  if (still) return;

  const hero = canvas.parentElement;
  new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; run(); }).observe(canvas);
  document.addEventListener("visibilitychange", run);
  hero.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse") return;
    const box = canvas.getBoundingClientRect();
    mouse = { x: e.clientX - box.left, y: e.clientY - box.top };
  });
  hero.addEventListener("pointerleave", () => { mouse = null; });
  hero.addEventListener("click", (e) => {
    if (e.target.closest("a")) return;
    for (const cube of cubes) {
      if (cube.free) continue;
      cube.speed = [cube.at[0] * 1.5 + spread(26), cube.at[1] * 2 + spread(26), spread(24)];
      cube.spin = [spread(1.4), spread(1.4), spread(1.4)];
      cube.wait = 0.45 + Math.random() * 0.7;
    }
  });
})();
