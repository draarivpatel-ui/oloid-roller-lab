/* Offline OloidRollerLab Canvas studio. No network, library, or external asset. */
(function attachOloidApp(global) {
  'use strict';

  var math = global.OloidMath;
  var vec = math.vec;
  var prefersReducedMotion = global.matchMedia && global.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var state = {
    radiusMm: 28,
    speed: 0.12,
    running: !prefersReducedMotion,
    phase: 0,
    distance: 0,
    lastTime: null,
    mesh: math.buildDisplayMesh(49, 9),
    wobble: math.rollingWobbleSummary(241),
    netPlus: math.developmentNet(181, 1, 1).rows,
    netMinus: math.developmentNet(181, -1, 1).rows,
    azimuth: -0.78,
    elevation: 0.43,
    cameraDistance: 5.3,
    dragging: false,
    lastPointer: null,
    selfTest: null,
    demo: {
      active: false,
      startTime: 0,
      netFocused: false,
      saved: null,
      finished: false,
      cancelledAt: null
    }
  };

  function byId(id) { return document.getElementById(id); }
  function fixed(value, places) { return Number(value).toFixed(places === undefined ? 3 : places); }
  function mm(value, places) { return fixed(value, places === undefined ? 2 : places) + ' mm'; }
  function clamp(value, lo, hi) { return Math.max(lo, Math.min(hi, value)); }

  function updateStaticAudit() {
    var r = state.radiusMm;
    byId('radius-value').textContent = fixed(r, 1) + ' mm';
    byId('speed-value').textContent = fixed(state.speed, 2) + ' cycles/s';
    byId('area-readout').textContent = mm(math.surfaceArea(r), 2) + '² = 4πr²';
    byId('volume-readout').textContent = mm(math.volume(r), 2) + '³ ≈ 3.0524184684r³';
    byId('ruling-readout').textContent = mm(math.SQRT3 * r, 6) + ' = √3r';
  }

  function runSelfTest(announce) {
    state.selfTest = math.selfTest();
    var text = state.selfTest.pass ? 'PASS' : 'CHECK';
    byId('selftest-readout').textContent = text +
      ': ruling error ' + state.selfTest.maxRulingError.toExponential(2) +
      ', |K| max ' + state.selfTest.curvatureMax.toExponential(2) +
      ', net ruling error ' + state.selfTest.maxNetRulingError.toExponential(2);
    byId('curvature-readout').textContent = 'K = 0; numerical max |K| ' + state.selfTest.curvatureMax.toExponential(1);
    if (announce) {
      byId('export-status').textContent = 'Offline self-test completed locally at radius-independent unit scale.';
    }
  }

  function fitCanvas(canvas) {
    var ratio = global.devicePixelRatio || 1;
    var box = canvas.getBoundingClientRect();
    var width = Math.max(320, Math.round((box.width || canvas.width) * ratio));
    var height = Math.max(220, Math.round((box.height || canvas.height) * ratio));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    return { width: width, height: height, ratio: ratio };
  }

  function makeCamera(width, height) {
    var target = [0, 0, 0.28];
    var ce = Math.cos(state.elevation);
    var eye = [
      target[0] + state.cameraDistance * ce * Math.cos(state.azimuth),
      target[1] + state.cameraDistance * ce * Math.sin(state.azimuth),
      target[2] + state.cameraDistance * Math.sin(state.elevation)
    ];
    var forward = vec.unit(vec.sub(target, eye));
    var right = vec.cross(forward, [0, 0, 1]);
    if (vec.norm(right) < 1e-8) { right = [1, 0, 0]; }
    right = vec.unit(right);
    var up = vec.unit(vec.cross(right, forward));
    var focal = Math.min(width, height) * 1.18;
    return {
      eye: eye,
      forward: forward,
      right: right,
      up: up,
      focal: focal,
      width: width,
      height: height,
      project: function project(point) {
        var rel = vec.sub(point, eye);
        var x = vec.dot(rel, right);
        var y = vec.dot(rel, up);
        var z = vec.dot(rel, forward);
        var scale = focal / Math.max(0.25, z);
        return {
          x: width * 0.5 + x * scale,
          y: height * 0.57 - y * scale,
          z: z,
          scale: scale
        };
      }
    };
  }

  function line2d(ctx, a, b, color, width) {
    ctx.strokeStyle = color;
    ctx.lineWidth = width || 1;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
  }

  function drawTable(ctx, camera) {
    var width = camera.width;
    var height = camera.height;
    var gradient = ctx.createLinearGradient(0, 0, 0, height);
    gradient.addColorStop(0, '#07101a');
    gradient.addColorStop(1, '#0b1825');
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, width, height);

    ctx.save();
    ctx.globalAlpha = 0.75;
    var spacing = 0.5;
    var travel = state.distance;
    var offset = ((travel % spacing) + spacing) % spacing;
    var x;
    var y;
    var a;
    var b;
    for (x = -3.5; x <= 3.501; x += spacing) {
      a = camera.project([x, -3.5 - offset, 0]);
      b = camera.project([x, 3.5 - offset, 0]);
      line2d(ctx, a, b, x === 0 ? 'rgba(88,214,255,0.34)' : 'rgba(83,119,145,0.24)', x === 0 ? 1.4 : 1);
    }
    for (y = -3.5; y <= 3.501; y += spacing) {
      a = camera.project([-3.5, y - offset, 0]);
      b = camera.project([3.5, y - offset, 0]);
      line2d(ctx, a, b, Math.abs(y) < 1e-6 ? 'rgba(255,200,87,0.32)' : 'rgba(83,119,145,0.22)', Math.abs(y) < 1e-6 ? 1.4 : 1);
    }
    ctx.restore();
  }

  function rollingTransform() {
    var frame = math.rollingFrameAt(state.phase);
    var rotation = math.rollingRotation(frame);
    // With target ruling direction +x, target lateral direction is -y.  The
    // contact generator midpoint is the local origin of the tabletop trace.
    var center = [0, -frame.lateral, frame.height];
    return { frame: frame, rotation: rotation, center: center };
  }

  function transformPoint(rotation, center, point) {
    return vec.add(math.matVec(rotation, point), center);
  }

  function shadeColor(sel, brightness, alpha) {
    var plus = sel === 0;
    var r = plus ? 48 : 78;
    var g = plus ? 164 : 125;
    var b = plus ? 205 : 225;
    var lift = Math.round(35 * brightness);
    return 'rgba(' + (r + lift) + ',' + (g + lift) + ',' + (b + lift) + ',' + alpha + ')';
  }

  function drawOloid(ctx, camera) {
    var transform = rollingTransform();
    var rotation = transform.rotation;
    var center = transform.center;
    var mesh = state.mesh;
    var projected = mesh.vertices.map(function projectVertex(vertex) {
      var world = transformPoint(rotation, center, vertex);
      var screen = camera.project(world);
      return { world: world, screen: screen };
    });
    var triangles = mesh.faces.map(function prepare(face, index) {
      var pa = projected[face[0]];
      var pb = projected[face[1]];
      var pc = projected[face[2]];
      var normal = vec.unit(vec.cross(vec.sub(pb.world, pa.world), vec.sub(pc.world, pa.world)));
      return {
        face: face,
        points: [pa.screen, pb.screen, pc.screen],
        normal: normal,
        depth: (pa.screen.z + pb.screen.z + pc.screen.z) / 3,
        index: index
      };
    });
    triangles.sort(function sortDepth(a, b) { return b.depth - a.depth; });

    var light = vec.unit([-0.35, -0.42, 0.84]);
    var wireframe = byId('show-wireframe').checked;
    triangles.forEach(function drawTriangle(triangle) {
      var brightness = Math.abs(vec.dot(triangle.normal, light));
      ctx.beginPath();
      ctx.moveTo(triangle.points[0].x, triangle.points[0].y);
      ctx.lineTo(triangle.points[1].x, triangle.points[1].y);
      ctx.lineTo(triangle.points[2].x, triangle.points[2].y);
      ctx.closePath();
      ctx.fillStyle = shadeColor(triangle.face[3], brightness, 0.86);
      ctx.fill();
      if (wireframe) {
        ctx.strokeStyle = 'rgba(5,18,28,0.30)';
        ctx.lineWidth = 0.55;
        ctx.stroke();
      }
    });

    if (byId('show-rulings').checked) {
      var tCount = mesh.tCount;
      var vCount = mesh.vCount;
      var stride = 4;
      for (var sel = 0; sel < 2; sel += 1) {
        for (var i = 0; i < tCount; i += stride) {
          var aIndex = sel * tCount * vCount + i * vCount;
          var bIndex = aIndex + vCount - 1;
          line2d(ctx, projected[aIndex].screen, projected[bIndex].screen, sel === 0 ? 'rgba(168,240,106,0.48)' : 'rgba(88,214,255,0.42)', 1.15);
        }
      }
      var frame = transform.frame;
      var ends = math.rulingEndpoints(frame.t, frame.zsign, 1);
      var contactA = camera.project(transformPoint(rotation, center, ends[0]));
      var contactB = camera.project(transformPoint(rotation, center, ends[1]));
      line2d(ctx, contactA, contactB, 'rgba(255,138,76,0.98)', 4.2);
    }

    var centerScreen = camera.project(center);
    var floorScreen = camera.project([center[0], center[1], 0]);
    ctx.save();
    ctx.setLineDash([5, 5]);
    line2d(ctx, centerScreen, floorScreen, 'rgba(255,255,255,0.42)', 1.2);
    ctx.restore();
    ctx.fillStyle = '#ffc857';
    ctx.beginPath();
    ctx.arc(centerScreen.x, centerScreen.y, Math.max(3, centerScreen.scale * 0.025), 0, math.TAU);
    ctx.fill();
    ctx.fillStyle = 'rgba(234,244,255,0.9)';
    ctx.font = Math.max(11, camera.height * 0.018) + 'px ui-monospace, monospace';
    ctx.fillText('center of mass', centerScreen.x + 8, centerScreen.y - 8);

    byId('height-readout').textContent = fixed(transform.frame.height * state.radiusMm, 3) + ' mm (' + fixed(transform.frame.height, 5) + 'r)';
    byId('lateral-readout').textContent = fixed(transform.frame.lateral * state.radiusMm, 3) + ' mm';
    var contactWorld = transformPoint(rotation, center, transform.frame.point);
    byId('contact-readout').textContent = 'contact generator t=' + fixed(transform.frame.t, 4) + ' rad, sheet ' + (transform.frame.zsign > 0 ? '+z' : '−z') + '; tabletop z residual ' + fixed(contactWorld[2] * state.radiusMm, 4) + ' mm';
    return transform;
  }

  function drawWobble() {
    var canvas = byId('wobble-canvas');
    var size = fitCanvas(canvas);
    var ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, size.width, size.height);
    ctx.fillStyle = '#08111c';
    ctx.fillRect(0, 0, size.width, size.height);
    var pad = 18;
    var plotW = size.width - pad * 2;
    var plotH = size.height - pad * 2;
    var hmin = state.wobble.heightMin;
    var hmax = state.wobble.heightMax;
    var lmin = state.wobble.lateralMin;
    var lmax = state.wobble.lateralMax;
    function xAt(i) { return pad + plotW * i / (state.wobble.heights.length - 1); }
    function yH(value) { return pad + plotH * (1 - (value - hmin) / Math.max(1e-9, hmax - hmin)); }
    function yL(value) { return pad + plotH * (1 - (value - lmin) / Math.max(1e-9, lmax - lmin)); }
    ctx.strokeStyle = 'rgba(145,168,188,0.25)';
    ctx.strokeRect(pad, pad, plotW, plotH);
    ctx.beginPath();
    state.wobble.heights.forEach(function eachHeight(value, i) {
      if (i === 0) { ctx.moveTo(xAt(i), yH(value)); } else { ctx.lineTo(xAt(i), yH(value)); }
    });
    ctx.strokeStyle = '#ffc857';
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.beginPath();
    state.wobble.laterals.forEach(function eachLateral(value, i) {
      if (i === 0) { ctx.moveTo(xAt(i), yL(value)); } else { ctx.lineTo(xAt(i), yL(value)); }
    });
    ctx.strokeStyle = '#58d6ff';
    ctx.lineWidth = 1.6;
    ctx.stroke();
    var px = pad + plotW * (((state.phase % 1) + 1) % 1);
    ctx.strokeStyle = 'rgba(255,255,255,0.45)';
    ctx.beginPath();
    ctx.moveTo(px, pad);
    ctx.lineTo(px, pad + plotH);
    ctx.stroke();
    ctx.fillStyle = '#ffc857';
    ctx.font = '11px ui-monospace, monospace';
    ctx.fillText('height', pad + 4, pad + 13);
    ctx.fillStyle = '#58d6ff';
    ctx.fillText('lateral', pad + 58, pad + 13);
  }

  function drawRollScene() {
    var canvas = byId('roll-canvas');
    var size = fitCanvas(canvas);
    var ctx = canvas.getContext('2d');
    var camera = makeCamera(size.width, size.height);
    drawTable(ctx, camera);
    drawOloid(ctx, camera);
    ctx.fillStyle = 'rgba(234,244,255,0.72)';
    ctx.font = Math.max(11, size.height * 0.017) + 'px ui-monospace, monospace';
    ctx.fillText('treadmill table • exact ruling highlight • phase ' + fixed(((state.phase % 1) + 1) % 1, 3), 18, size.height - 18);
    drawWobble();
  }

  function collectNetBounds(rows) {
    var minX = Infinity;
    var maxX = -Infinity;
    var minY = Infinity;
    var maxY = -Infinity;
    rows.forEach(function eachRow(row) {
      [row.a, row.b].forEach(function eachPoint(point) {
        minX = Math.min(minX, point[0]);
        maxX = Math.max(maxX, point[0]);
        minY = Math.min(minY, point[1]);
        maxY = Math.max(maxY, point[1]);
      });
    });
    return { minX: minX, maxX: maxX, minY: minY, maxY: maxY, width: maxX - minX, height: maxY - minY };
  }

  function drawNetPiece(ctx, rows, box, label, colors) {
    var bounds = collectNetBounds(rows);
    var scale = Math.min((box.w - 28) / bounds.width, (box.h - 34) / bounds.height);
    function tx(point) {
      return [box.x + 14 + (point[0] - bounds.minX) * scale, box.y + 12 + (point[1] - bounds.minY) * scale];
    }
    var i;
    for (i = 0; i < rows.length - 1; i += 1) {
      var a0 = tx(rows[i].a);
      var a1 = tx(rows[i + 1].a);
      var b1 = tx(rows[i + 1].b);
      var b0 = tx(rows[i].b);
      ctx.beginPath();
      ctx.moveTo(a0[0], a0[1]);
      ctx.lineTo(a1[0], a1[1]);
      ctx.lineTo(b1[0], b1[1]);
      ctx.lineTo(b0[0], b0[1]);
      ctx.closePath();
      ctx.fillStyle = i % 2 ? colors.fillA : colors.fillB;
      ctx.fill();
    }
    ctx.strokeStyle = colors.ruling;
    ctx.lineWidth = 0.8;
    for (i = 0; i < rows.length; i += 6) {
      var ra = tx(rows[i].a);
      var rb = tx(rows[i].b);
      ctx.beginPath();
      ctx.moveTo(ra[0], ra[1]);
      ctx.lineTo(rb[0], rb[1]);
      ctx.stroke();
    }
    ['a', 'b'].forEach(function outline(which) {
      ctx.beginPath();
      rows.forEach(function eachRow(row, index) {
        var p = tx(row[which]);
        if (index === 0) { ctx.moveTo(p[0], p[1]); } else { ctx.lineTo(p[0], p[1]); }
      });
      ctx.strokeStyle = which === 'a' ? '#ffc857' : '#ff8a4c';
      ctx.lineWidth = 2;
      ctx.stroke();
    });
    ctx.fillStyle = '#eaf4ff';
    ctx.font = '700 13px ui-monospace, monospace';
    ctx.fillText(label, box.x + 12, box.y + box.h - 12);
    ctx.fillStyle = 'rgba(145,168,188,0.9)';
    ctx.font = '11px ui-monospace, monospace';
    ctx.fillText('orange boundary = circle A arc; red boundary = circle B cusp seam; every internal line = √3r', box.x + 12, box.y + box.h - 30);
  }

  function drawNetCanvas() {
    var canvas = byId('net-canvas');
    var size = fitCanvas(canvas);
    var ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, size.width, size.height);
    ctx.fillStyle = '#07101a';
    ctx.fillRect(0, 0, size.width, size.height);
    var plus = state.netPlus;
    var minus = state.netMinus;
    var halfW = size.width / 2;
    drawNetPiece(ctx, plus, { x: 0, y: 0, w: halfW, h: size.height }, '+z sheet development (branch +1)', {
      fillA: 'rgba(88,214,255,0.15)', fillB: 'rgba(88,214,255,0.08)', ruling: 'rgba(168,240,106,0.48)'
    });
    drawNetPiece(ctx, minus, { x: halfW, y: 0, w: halfW, h: size.height }, '−z sheet development (branch −1)', {
      fillA: 'rgba(255,200,87,0.14)', fillB: 'rgba(255,200,87,0.075)', ruling: 'rgba(168,240,106,0.48)'
    });
    ctx.strokeStyle = 'rgba(88,214,255,0.20)';
    ctx.beginPath();
    ctx.moveTo(halfW, 0);
    ctx.lineTo(halfW, size.height);
    ctx.stroke();
  }

  function fmtSvg(value) {
    return Number(value).toFixed(4);
  }

  function netPath(rows, which) {
    return rows.map(function each(row, index) {
      return (index === 0 ? 'M' : 'L') + fmtSvg(row[which][0]) + ' ' + fmtSvg(row[which][1]);
    }).join('');
  }

  function shiftedRows(rows, dx, dy) {
    return rows.map(function clone(row) {
      return {
        a: [row.a[0] + dx, row.a[1] + dy],
        b: [row.b[0] + dx, row.b[1] + dy],
        t: row.t
      };
    });
  }

  function makeNetSvg() {
    var radius = state.radiusMm;
    var samples = 181;
    var plus = math.developmentNet(samples, 1, radius).rows;
    var minus = math.developmentNet(samples, -1, radius).rows;
    var margin = 12;
    var gap = 16;
    var plusBounds = collectNetBounds(plus);
    var minusBounds = collectNetBounds(minus);
    var width = plusBounds.width + minusBounds.width + margin * 2 + gap;
    var height = Math.max(plusBounds.height, minusBounds.height) + margin * 2 + 15;
    plus = shiftedRows(plus, margin - plusBounds.minX, margin - plusBounds.minY);
    minus = shiftedRows(minus, margin + plusBounds.width + gap - minusBounds.minX, margin - minusBounds.minY);

    function piece(rows, label, color) {
      var chunks = [];
      chunks.push('<path d="' + netPath(rows, 'a') + '" fill="none" stroke="#c78d1b" stroke-width="0.45"/>');
      chunks.push('<path d="' + netPath(rows, 'b') + '" fill="none" stroke="#c7481f" stroke-width="0.45"/>');
      for (var i = 0; i < rows.length; i += 6) {
        chunks.push('<line x1="' + fmtSvg(rows[i].a[0]) + '" y1="' + fmtSvg(rows[i].a[1]) + '" x2="' + fmtSvg(rows[i].b[0]) + '" y2="' + fmtSvg(rows[i].b[1]) + '" stroke="' + color + '" stroke-width="0.16"/>');
      }
      chunks.push('<text x="' + fmtSvg(rows[0].a[0]) + '" y="' + fmtSvg(height - 4) + '" font-family="monospace" font-size="3.2" fill="#111">' + label + '; rulings sqrt(3)r; deterministic intrinsic development</text>');
      return chunks.join('\n    ');
    }

    return '<?xml version="1.0" encoding="UTF-8"?>\n' +
      '<svg xmlns="http://www.w3.org/2000/svg" width="' + fmtSvg(width) + 'mm" height="' + fmtSvg(height) + 'mm" viewBox="0 0 ' + fmtSvg(width) + ' ' + fmtSvg(height) + '">\n' +
      '  <title>OloidRollerLab deterministic unrolled net</title>\n' +
      '  <desc>Radius ' + fmtSvg(radius) + ' mm. Mirrored z-positive and z-negative developable oloid paper pieces. Constant ruling length sqrt(3)r.</desc>\n' +
      '  <rect width="100%" height="100%" fill="white"/>\n' +
      '  <g id="plus-z-sheet">\n    ' + piece(plus, '+z sheet', '#397d22') + '\n  </g>\n' +
      '  <g id="minus-z-sheet">\n    ' + piece(minus, '-z sheet', '#397d22') + '\n  </g>\n' +
      '</svg>\n';
  }

  function exportSvg() {
    var svg = makeNetSvg();
    var blob = new Blob([svg], { type: 'image/svg+xml;charset=utf-8' });
    var url = URL.createObjectURL(blob);
    var anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'oloid_net_r' + fixed(state.radiusMm, 1).replace('.', 'p') + 'mm.svg';
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    global.setTimeout(function revoke() { URL.revokeObjectURL(url); }, 1000);
    byId('export-status').textContent = 'Exported ' + anchor.download + ' locally; byte sequence is deterministic for radius ' + fixed(state.radiusMm, 1) + ' mm.';
  }

  function cancelDemo() {
    if (!state.demo.active) { return; }
    var elapsed = (performance.now() - state.demo.startTime) / 1000;
    state.demo.active = false;
    state.demo.cancelledAt = elapsed;
    byId('judge-demo').disabled = false;
    byId('cancel-demo').disabled = true;
    byId('replay-demo').disabled = false;
    byId('demo-status').textContent = 'Demo cancelled at ' + fixed(elapsed, 1) + ' s. Replay starts deterministically from zero.';
    byId('demo-countdown').textContent = 'Cancelled';
  }

  function finishDemo() {
    state.demo.active = false;
    state.demo.finished = true;
    byId('judge-demo').disabled = false;
    byId('cancel-demo').disabled = true;
    byId('replay-demo').disabled = false;
    byId('demo-status').textContent = 'Demo completed: rolling, rulings/curvature, and unrolled net phases all replayed locally.';
    byId('demo-countdown').textContent = 'Complete';
    byId('demo-progress').style.width = '100%';
  }

  function startDemo() {
    state.demo.active = true;
    state.demo.netFocused = false;
    state.demo.startTime = performance.now();
    state.demo.cancelledAt = null;
    state.running = true;
    byId('show-rulings').checked = true;
    byId('judge-demo').disabled = true;
    byId('cancel-demo').disabled = false;
    byId('replay-demo').disabled = true;
    byId('demo-status').textContent = 'Demo running: phase 1/3, wobbling roll.';
    byId('demo-countdown').textContent = '30.0 s';
  }

  function updateDemo(now) {
    if (!state.demo.active) { return; }
    var elapsed = (now - state.demo.startTime) / 1000;
    if (elapsed >= 30) {
      finishDemo();
      return;
    }
    var remaining = 30 - elapsed;
    byId('demo-countdown').textContent = fixed(remaining, 1) + ' s';
    byId('demo-progress').style.width = fixed(100 * elapsed / 30, 2) + '%';
    if (elapsed < 10) {
      state.speed = 0.15;
      state.azimuth += 0.0018;
      byId('demo-status').textContent = 'Demo phase 1/3: tangent-plane rolling and center-of-mass wobble.';
    } else if (elapsed < 20) {
      state.speed = 0.10;
      byId('show-rulings').checked = true;
      byId('show-wireframe').checked = true;
      byId('demo-status').textContent = 'Demo phase 2/3: constant √3r rulings and K=0 developable mesh.';
    } else {
      state.speed = 0.06;
      byId('demo-status').textContent = 'Demo phase 3/3: exact intrinsic unrolled paper net. Use the export button after the demo if desired.';
      if (!state.demo.netFocused) {
        state.demo.netFocused = true;
        byId('net-canvas').scrollIntoView({ behavior: prefersReducedMotion ? 'auto' : 'smooth', block: 'center' });
      }
    }
  }

  function frame(now) {
    if (state.lastTime === null) { state.lastTime = now; }
    var dt = Math.min(0.05, (now - state.lastTime) / 1000);
    state.lastTime = now;
    updateDemo(now);
    if (state.running) {
      state.phase = (state.phase + state.speed * dt) % 1;
      state.distance += state.speed * dt * math.TAU;
    }
    drawRollScene();
    drawNetCanvas();
    global.requestAnimationFrame(frame);
  }

  function attachEvents() {
    byId('radius-slider').addEventListener('input', function onRadius(event) {
      state.radiusMm = Number(event.target.value);
      updateStaticAudit();
    });
    byId('speed-slider').addEventListener('input', function onSpeed(event) {
      state.speed = Number(event.target.value);
      updateStaticAudit();
    });
    byId('play-pause').addEventListener('click', function onPlayPause() {
      state.running = !state.running;
      byId('play-pause').textContent = state.running ? 'Pause roll' : 'Resume roll';
    });
    byId('reset-view').addEventListener('click', function onReset() {
      state.azimuth = -0.78;
      state.elevation = 0.43;
      state.cameraDistance = 5.3;
    });
    byId('run-selftest').addEventListener('click', function onSelftest() { runSelfTest(true); });
    byId('export-svg').addEventListener('click', exportSvg);
    byId('judge-demo').addEventListener('click', startDemo);
    byId('replay-demo').addEventListener('click', startDemo);
    byId('cancel-demo').addEventListener('click', cancelDemo);

    var canvas = byId('roll-canvas');
    canvas.addEventListener('pointerdown', function onDown(event) {
      state.dragging = true;
      state.lastPointer = [event.clientX, event.clientY];
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener('pointermove', function onMove(event) {
      if (!state.dragging) { return; }
      var dx = event.clientX - state.lastPointer[0];
      var dy = event.clientY - state.lastPointer[1];
      state.lastPointer = [event.clientX, event.clientY];
      state.azimuth += dx * 0.006;
      state.elevation = clamp(state.elevation + dy * 0.004, 0.12, 1.25);
    });
    canvas.addEventListener('pointerup', function onUp(event) {
      state.dragging = false;
      try { canvas.releasePointerCapture(event.pointerId); } catch (ignore) { /* already released */ }
    });
    canvas.addEventListener('wheel', function onWheel(event) {
      event.preventDefault();
      state.cameraDistance = clamp(state.cameraDistance + event.deltaY * 0.003, 3.4, 8.5);
    }, { passive: false });
  }

  function init() {
    if (!math) {
      document.body.innerHTML = '<main class="panel"><h1>OloidRollerLab failed to load its local math module.</h1></main>';
      return;
    }
    attachEvents();
    if (!state.running) { byId('play-pause').textContent = 'Resume roll'; }
    updateStaticAudit();
    runSelfTest(false);
    drawRollScene();
    drawNetCanvas();
    global.requestAnimationFrame(frame);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
}(window));
