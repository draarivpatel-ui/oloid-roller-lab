/* Dependency-free oloid differential geometry for the offline browser studio. */
(function attachOloidMath(global) {
  'use strict';

  var TAU = Math.PI * 2;
  var T_MAX = Math.PI * 2 / 3;
  var SQRT3 = Math.sqrt(3);

  function add(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
  function sub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function mul(a, s) { return [a[0] * s, a[1] * s, a[2] * s]; }
  function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function cross(a, b) {
    return [
      a[1] * b[2] - a[2] * b[1],
      a[2] * b[0] - a[0] * b[2],
      a[0] * b[1] - a[1] * b[0]
    ];
  }
  function norm(a) { return Math.sqrt(dot(a, a)); }
  function unit(a) {
    var length = norm(a);
    if (!length) { throw new Error('zero vector'); }
    return mul(a, 1 / length);
  }
  function dist(a, b) { return norm(sub(a, b)); }
  function clamp(x, lo, hi) { return Math.max(lo, Math.min(hi, x)); }

  function pointA(t, r) {
    r = r === undefined ? 1 : r;
    if (Math.abs(Math.abs(t) - T_MAX) < 1e-13) {
      return [Math.sign(t || 1) * SQRT3 * r / 2, 0, 0];
    }
    return [r * Math.sin(t), r * (-0.5 - Math.cos(t)), 0];
  }

  function pointB(t, zsign, r) {
    r = r === undefined ? 1 : r;
    var c = Math.cos(t);
    var radical = 1 + 2 * c;
    if (radical <= 1e-13) {
      return [0, 1.5 * r, 0];
    }
    var denominator = 1 + c;
    return [
      0,
      r * (0.5 - c / denominator),
      zsign * r * Math.sqrt(radical) / denominator
    ];
  }

  function surfacePoint(t, v, zsign, r) {
    var a = pointA(t, r);
    var b = pointB(t, zsign, r);
    return add(mul(a, 1 - v), mul(b, v));
  }

  function rulingEndpoints(t, zsign, r) {
    return [pointA(t, r), pointB(t, zsign, r)];
  }

  function rulingLength(t, r) {
    var ends = rulingEndpoints(t, 1, r);
    return dist(ends[0], ends[1]);
  }

  function derivA(t, r) {
    return [r * Math.cos(t), r * Math.sin(t), 0];
  }

  function secondA(t, r) {
    return [-r * Math.sin(t), r * Math.cos(t), 0];
  }

  function derivB(t, zsign, r) {
    var c = Math.cos(t);
    var s = Math.sin(t);
    var q = Math.max(1e-30, 1 + 2 * c);
    var denominator = 1 + c;
    return [
      0,
      r * s / (denominator * denominator),
      zsign * r * s * c / (denominator * denominator * Math.sqrt(q))
    ];
  }

  function metricFunctions(t) {
    var a = pointA(t, 1);
    var b = pointB(t, 1, 1);
    var ap = derivA(t, 1);
    var bp = derivB(t, 1, 1);
    var app = secondA(t, 1);
    var d = sub(b, a);
    var dp = sub(bp, ap);
    return {
      f: dot(ap, d),
      q: dot(ap, dp),
      fp: dot(app, d) + dot(ap, dp),
      w2: dot(dp, dp)
    };
  }

  function developmentAngleData(t, branch) {
    var length = SQRT3;
    var endpoint = Math.abs(Math.abs(t) - T_MAX) < 1e-11;
    if (endpoint) {
      return {
        alpha: branch * (t > 0 ? 0 : Math.PI),
        phiPrime: 0,
        f: t > 0 ? length : -length,
        q: 2,
        fp: 2
      };
    }
    var values = metricFunctions(t);
    var cosine = clamp(values.f / length, -1, 1);
    var alpha = branch * Math.acos(cosine);
    var sineAlpha = Math.sin(alpha);
    var thetaPrime = -values.q / (length * sineAlpha);
    var alphaPrime = branch * (-(values.fp / length) / Math.sqrt(Math.max(1e-30, 1 - cosine * cosine)));
    return {
      alpha: alpha,
      phiPrime: thetaPrime - alphaPrime,
      f: values.f,
      q: values.q,
      fp: values.fp,
      w2: values.w2
    };
  }

  function developmentNet(samples, branch, radius) {
    samples = samples || 181;
    branch = branch || 1;
    radius = radius === undefined ? 1 : radius;
    if (samples < 25 || samples % 2 === 0) { throw new Error('odd sample count of at least 25 required'); }
    var centerIndex = Math.floor(samples / 2);
    var ts = [];
    var alphas = [];
    var rates = [];
    var negative = [];
    var center = centerIndex;
    var i;
    for (i = 0; i <= center; i += 1) {
      negative.push(-T_MAX + T_MAX * i / center);
    }
    ts = negative.concat(negative.slice(0, -1).reverse().map(function neg(value) { return -value; }));
    for (i = 0; i < samples; i += 1) {
      var data = developmentAngleData(ts[i], branch);
      alphas.push(data.alpha);
      rates.push(data.phiPrime);
    }
    var phi = new Array(samples).fill(0);
    var xs = new Array(samples).fill(0);
    var ys = new Array(samples).fill(0);
    var step;
    for (i = center + 1; i < samples; i += 1) {
      step = ts[i] - ts[i - 1];
      phi[i] = phi[i - 1] + 0.5 * (rates[i - 1] + rates[i]) * step;
    }
    for (i = center - 1; i >= 0; i -= 1) {
      step = ts[i + 1] - ts[i];
      phi[i] = phi[i + 1] - 0.5 * (rates[i] + rates[i + 1]) * step;
    }
    for (i = center + 1; i < samples; i += 1) {
      step = ts[i] - ts[i - 1];
      xs[i] = xs[i - 1] + 0.5 * (Math.cos(phi[i - 1]) + Math.cos(phi[i])) * step;
      ys[i] = ys[i - 1] + 0.5 * (Math.sin(phi[i - 1]) + Math.sin(phi[i])) * step;
    }
    for (i = center - 1; i >= 0; i -= 1) {
      step = ts[i + 1] - ts[i];
      xs[i] = xs[i + 1] - 0.5 * (Math.cos(phi[i]) + Math.cos(phi[i + 1])) * step;
      ys[i] = ys[i + 1] - 0.5 * (Math.sin(phi[i]) + Math.sin(phi[i + 1])) * step;
    }
    var rows = [];
    var ruling = SQRT3 * radius;
    for (i = 0; i < samples; i += 1) {
      var theta = phi[i] + alphas[i];
      var ax = radius * xs[i];
      var ay = radius * ys[i];
      rows.push({
        t: ts[i],
        alpha: alphas[i],
        phi: phi[i],
        theta: theta,
        a: [ax, ay],
        b: [ax + ruling * Math.cos(theta), ay + ruling * Math.sin(theta)]
      });
    }
    return { rows: rows, branch: branch, radius: radius, rulingLength: ruling };
  }

  function buildDisplayMesh(tCount, vCount) {
    tCount = tCount || 49;
    vCount = vCount || 9;
    var vertices = [];
    var faces = [];
    var center = Math.floor(tCount / 2);
    var negative = [];
    var ts;
    var i;
    for (i = 0; i <= center; i += 1) { negative.push(-T_MAX + T_MAX * i / center); }
    ts = negative.concat(negative.slice(0, -1).reverse().map(function neg(value) { return -value; }));
    function vertexIndex(sel, i, j) { return sel * tCount * vCount + i * vCount + j; }
    var sel;
    for (sel = 0; sel < 2; sel += 1) {
      var zsign = sel === 0 ? 1 : -1;
      for (i = 0; i < tCount; i += 1) {
        for (var j = 0; j < vCount; j += 1) {
          vertices.push(surfacePoint(ts[i], j / (vCount - 1), zsign, 1));
        }
      }
    }
    for (sel = 0; sel < 2; sel += 1) {
      for (i = 0; i < tCount - 1; i += 1) {
        for (var j2 = 0; j2 < vCount - 1; j2 += 1) {
          var a = vertexIndex(sel, i, j2);
          var b = vertexIndex(sel, i + 1, j2);
          var c = vertexIndex(sel, i + 1, j2 + 1);
          var d = vertexIndex(sel, i, j2 + 1);
          if (i === tCount - 2) {
            faces.push([a, b, d, sel]);
            faces.push([b, c, d, sel]);
          } else {
            faces.push([a, b, c, sel]);
            faces.push([a, c, d, sel]);
          }
        }
      }
    }
    return { vertices: vertices, faces: faces, ts: ts, tCount: tCount, vCount: vCount };
  }

  function tangentFrame(t, zsign, radius) {
    radius = radius === undefined ? 1 : radius;
    if (Math.abs(Math.abs(t) - T_MAX) < 1e-10) {
      t = (t < 0 ? -1 : 1) * (T_MAX - 1e-7);
    }
    var ends = rulingEndpoints(t, zsign, radius);
    var a = ends[0];
    var b = ends[1];
    var ruling = sub(b, a);
    var da = derivA(t, radius);
    var normal = unit(cross(ruling, da));
    var midpoint = mul(add(a, b), 0.5);
    var signedCenter = -dot(normal, midpoint);
    if (signedCenter > 0) {
      normal = mul(normal, -1);
      signedCenter = -signedCenter;
    }
    var rulingUnit = unit(ruling);
    var lateralDirection = unit(cross(normal, rulingUnit));
    return {
      point: midpoint,
      normal: normal,
      ruling: rulingUnit,
      lateralDirection: lateralDirection,
      centerSignedDistance: signedCenter,
      height: -signedCenter,
      lateral: dot(mul(midpoint, -1), lateralDirection),
      t: t,
      zsign: zsign
    };
  }

  function rollingFrameAt(phase) {
    var wrapped = ((phase % 1) + 1) % 1;
    if (wrapped < 0.5) {
      return tangentFrame(-T_MAX + 4 * T_MAX * wrapped, 1, 1);
    }
    return tangentFrame(T_MAX - 4 * T_MAX * (wrapped - 0.5), -1, 1);
  }

  function rollingWobbleSummary(samples) {
    samples = samples || 241;
    var heights = [];
    var laterals = [];
    for (var i = 0; i < samples; i += 1) {
      var frame = rollingFrameAt(i / samples);
      heights.push(frame.height);
      laterals.push(frame.lateral);
    }
    return {
      heights: heights,
      laterals: laterals,
      heightMin: Math.min.apply(null, heights),
      heightMax: Math.max.apply(null, heights),
      lateralMin: Math.min.apply(null, laterals),
      lateralMax: Math.max.apply(null, laterals)
    };
  }

  function transpose(m) {
    return [
      [m[0][0], m[1][0], m[2][0]],
      [m[0][1], m[1][1], m[2][1]],
      [m[0][2], m[1][2], m[2][2]]
    ];
  }

  function matMul(a, b) {
    var out = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
    for (var i = 0; i < 3; i += 1) {
      for (var j = 0; j < 3; j += 1) {
        out[i][j] = a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j];
      }
    }
    return out;
  }

  function matVec(m, v) {
    return [
      m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2],
      m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
      m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2]
    ];
  }

  function rollingRotation(frame) {
    // Body basis columns: ruling u, in-plane lateral w, outward normal n.
    var u = frame.ruling;
    var w = frame.lateralDirection;
    var n = frame.normal;
    var body = [
      [u[0], w[0], n[0]],
      [u[1], w[1], n[1]],
      [u[2], w[2], n[2]]
    ];
    var targetU = [1, 0, 0];
    var targetN = [0, 0, -1];
    var targetW = cross(targetN, targetU);
    var target = [
      [targetU[0], targetW[0], targetN[0]],
      [targetU[1], targetW[1], targetN[1]],
      [targetU[2], targetW[2], targetN[2]]
    ];
    return matMul(target, transpose(body));
  }

  function simpson(fn, lower, upper, intervals) {
    var h = (upper - lower) / intervals;
    var total = fn(lower) + fn(upper);
    var odd = 0;
    var even = 0;
    for (var i = 1; i < intervals; i += 1) {
      if (i % 2) { odd += fn(lower + i * h); } else { even += fn(lower + i * h); }
    }
    return h * (total + 4 * odd + 2 * even) / 3;
  }

  function ellipticK(m) {
    return simpson(function integrand(theta) { return 1 / Math.sqrt(1 - m * Math.sin(theta) * Math.sin(theta)); }, 0, Math.PI / 2, 512);
  }

  function ellipticE(m) {
    return simpson(function integrand(theta) { return Math.sqrt(1 - m * Math.sin(theta) * Math.sin(theta)); }, 0, Math.PI / 2, 512);
  }

  function volume(radius) {
    return (2 / 3) * (2 * ellipticE(0.75) + ellipticK(0.75)) * Math.pow(radius, 3);
  }

  function numericalGaussianCurvature(t, v, zsign) {
    var h = 1e-5;
    function p(tt, vv) { return surfacePoint(tt, vv, zsign, 1); }
    var center = p(t, v);
    var pt = mul(sub(p(t + h, v), p(t - h, v)), 1 / (2 * h));
    var pv = mul(sub(p(t, v + h), p(t, v - h)), 1 / (2 * h));
    var ptt = mul(add(sub(p(t + h, v), mul(center, 2)), p(t - h, v)), 1 / (h * h));
    var pvv = [0, 0, 0];
    var ptv = mul(sub(sub(p(t + h, v + h), p(t + h, v - h)), sub(p(t - h, v + h), p(t - h, v - h))), 1 / (4 * h * h));
    var normal = unit(cross(pt, pv));
    var E = dot(pt, pt);
    var F = dot(pt, pv);
    var G = dot(pv, pv);
    var L = dot(normal, ptt);
    var M = dot(normal, ptv);
    var N = dot(normal, pvv);
    return (L * N - M * M) / (E * G - F * F);
  }

  function selfTest() {
    var maxRulingError = 0;
    var i;
    for (i = 0; i < 37; i += 1) {
      var t = -T_MAX + (i + 0.31) * (2 * T_MAX / 37);
      maxRulingError = Math.max(maxRulingError, Math.abs(rulingLength(t, 1) - SQRT3));
    }
    var curvatureMax = 0;
    var samples = [[-1.5, 0.2], [-0.7, 0.65], [0.3, 0.45], [1.7, 0.8]];
    for (i = 0; i < samples.length; i += 1) {
      curvatureMax = Math.max(curvatureMax, Math.abs(numericalGaussianCurvature(samples[i][0], samples[i][1], 1)));
    }
    var net = developmentNet(121, 1, 1);
    var maxNetRulingError = 0;
    for (i = 0; i < net.rows.length; i += 7) {
      maxNetRulingError = Math.max(maxNetRulingError, Math.abs(Math.hypot(net.rows[i].b[0] - net.rows[i].a[0], net.rows[i].b[1] - net.rows[i].a[1]) - SQRT3));
    }
    return {
      pass: maxRulingError < 2e-12 && curvatureMax < 2e-4 && maxNetRulingError < 2e-12,
      maxRulingError: maxRulingError,
      curvatureMax: curvatureMax,
      maxNetRulingError: maxNetRulingError,
      exactAreaCoefficient: 4 * Math.PI,
      volumeCoefficient: volume(1)
    };
  }

  global.OloidMath = {
    TAU: TAU,
    T_MAX: T_MAX,
    SQRT3: SQRT3,
    pointA: pointA,
    pointB: pointB,
    surfacePoint: surfacePoint,
    rulingEndpoints: rulingEndpoints,
    rulingLength: rulingLength,
    developmentNet: developmentNet,
    developmentAngleData: developmentAngleData,
    metricFunctions: metricFunctions,
    buildDisplayMesh: buildDisplayMesh,
    tangentFrame: tangentFrame,
    rollingFrameAt: rollingFrameAt,
    rollingWobbleSummary: rollingWobbleSummary,
    rollingRotation: rollingRotation,
    matVec: matVec,
    volume: volume,
    surfaceArea: function surfaceArea(radius) { return 4 * Math.PI * radius * radius; },
    selfTest: selfTest,
    vec: { add: add, sub: sub, mul: mul, dot: dot, cross: cross, norm: norm, unit: unit, dist: dist }
  };
}(window));
