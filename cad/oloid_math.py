"""Exact and numerical differential geometry for the Paul Schatz oloid.

The module is deliberately dependency-free.  It uses the classical
Dirnboeck-Stachel coordinate model: two unit-radius circles lie in
perpendicular planes, their centers are one radius apart, and the oloid is
their convex hull.  In millimetre-scaled coordinates the circles are

    kA: x^2 + (y + r/2)^2 = r^2, z = 0
    kB: (y - r/2)^2 + z^2 = r^2, x = 0.

Only the exposed 4*pi/3 arcs participate in the convex hull.  The surface is
ruled by segments of constant length sqrt(3)*r.  The sign parameter selects
the z-positive or z-negative ruled sheet.
"""

import math

TAU = math.tau if hasattr(math, 'tau') else 2.0 * math.pi
T_MAX = 2.0 * math.pi / 3.0
RULING_COEFFICIENT = math.sqrt(3.0)
SURFACE_AREA_COEFFICIENT = 4.0 * math.pi
VOLUME_COEFFICIENT = 3.05241846842437
ENDPOINT_COSINE_TOLERANCE = 1.0e-13


def clamp(value, low, high):
    return max(low, min(high, value))


def add3(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub3(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul3(a, scalar):
    return (a[0] * scalar, a[1] * scalar, a[2] * scalar)


def dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross3(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def norm3(a):
    return math.sqrt(dot3(a, a))


def unit3(a):
    length = norm3(a)
    if length == 0.0:
        raise ValueError('cannot normalize a zero vector')
    return mul3(a, 1.0 / length)


def distance3(a, b):
    return norm3(sub3(a, b))


def symmetric_parameter_samples(count):
    """Odd-length, exactly mirror-symmetric samples on [-T_MAX, T_MAX]."""
    if count < 5 or count % 2 == 0:
        raise ValueError('oloid parameter sample count must be odd and at least 5')
    center = count // 2
    negative_half = [-T_MAX + T_MAX * index / center for index in range(center + 1)]
    return negative_half + [-value for value in reversed(negative_half[:-1])]


def circle_a_point(t, radius=1.0):
    """Point on the exposed arc of circle kA."""
    if abs(abs(t) - T_MAX) < 1.0e-14:
        side = 1.0 if t >= 0.0 else -1.0
        return (side * math.sqrt(3.0) * radius / 2.0, 0.0, 0.0)
    return (
        radius * math.sin(t),
        radius * (-0.5 - math.cos(t)),
        0.0,
    )


def circle_b_point(t, zsign=1, radius=1.0):
    """Point on the exposed arc of circle kB paired with circle A at t."""
    if zsign not in (-1, 1):
        raise ValueError('zsign must be +1 or -1')
    cosine = math.cos(t)
    radical = 1.0 + 2.0 * cosine
    if radical <= ENDPOINT_COSINE_TOLERANCE:
        # The exact endpoints are c = -1/2.  Snapping them avoids a tiny
        # floating-point z residue that would otherwise prevent seam welding.
        return (0.0, 1.5 * radius, 0.0)
    denominator = 1.0 + cosine
    return (
        0.0,
        radius * (0.5 - cosine / denominator),
        zsign * radius * math.sqrt(radical) / denominator,
    )


def ruling_endpoints(t, zsign=1, radius=1.0):
    return circle_a_point(t, radius), circle_b_point(t, zsign, radius)


def ruling_vector(t, zsign=1, radius=1.0):
    a, b = ruling_endpoints(t, zsign, radius)
    return sub3(b, a)


def ruling_length(t, radius=1.0):
    a, b = ruling_endpoints(t, 1, radius)
    return distance3(a, b)


def surface_point(t, v, zsign=1, radius=1.0):
    """Ruled-surface point P(t,v)=(1-v)A(t)+vB(t)."""
    if not 0.0 <= v <= 1.0:
        raise ValueError('v must lie in [0, 1]')
    a, b = ruling_endpoints(t, zsign, radius)
    return add3(mul3(a, 1.0 - v), mul3(b, v))


class Jet(object):
    """Second-degree Taylor jet for exact-by-construction chain derivatives.

    The represented tuple is (value, first derivative, second derivative)
    with respect to the independent surface parameter.  This is not a finite
    difference stencil; every operation applies the analytic chain rule.
    """

    __slots__ = ('value', 'first', 'second')

    def __init__(self, value, first=0.0, second=0.0):
        self.value = float(value)
        self.first = float(first)
        self.second = float(second)

    def _coerce(self, other):
        if isinstance(other, Jet):
            return other
        return Jet(other)

    def __add__(self, other):
        other = self._coerce(other)
        return Jet(self.value + other.value, self.first + other.first, self.second + other.second)

    __radd__ = __add__

    def __sub__(self, other):
        other = self._coerce(other)
        return Jet(self.value - other.value, self.first - other.first, self.second - other.second)

    def __rsub__(self, other):
        return self._coerce(other).__sub__(self)

    def __mul__(self, other):
        other = self._coerce(other)
        return Jet(
            self.value * other.value,
            self.first * other.value + self.value * other.first,
            self.second * other.value + 2.0 * self.first * other.first + self.value * other.second,
        )

    __rmul__ = __mul__

    def __truediv__(self, other):
        other = self._coerce(other)
        if other.value == 0.0:
            raise ZeroDivisionError('jet division by zero')
        g = other.value
        gp = other.first
        gpp = other.second
        return Jet(
            self.value / g,
            (self.first * g - self.value * gp) / (g * g),
            self.second / g
            - 2.0 * self.first * gp / (g * g)
            + self.value * (2.0 * gp * gp / (g ** 3) - gpp / (g * g)),
        )

    def __rtruediv__(self, other):
        return self._coerce(other).__truediv__(self)

    def sqrt(self):
        if self.value <= 0.0:
            raise ValueError('sqrt jet requires a positive value')
        root = math.sqrt(self.value)
        return Jet(
            root,
            self.first / (2.0 * root),
            self.second / (2.0 * root) - self.first * self.first / (4.0 * self.value * root),
        )

    def sin(self):
        return Jet(
            math.sin(self.value),
            math.cos(self.value) * self.first,
            -math.sin(self.value) * self.first * self.first + math.cos(self.value) * self.second,
        )

    def cos(self):
        return Jet(
            math.cos(self.value),
            -math.sin(self.value) * self.first,
            -math.cos(self.value) * self.first * self.first - math.sin(self.value) * self.second,
        )


def _jet_circle_derivatives(t, zsign):
    tj = Jet(t, 1.0, 0.0)
    cosine = tj.cos()
    sine = tj.sin()
    denominator = Jet(1.0) + cosine
    radical = (Jet(1.0) + 2.0 * cosine).sqrt()
    a = (sine, Jet(-0.5) - cosine, Jet(0.0))
    b = (Jet(0.0), Jet(0.5) - cosine / denominator, zsign * radical / denominator)
    return a, b


def _jet_tuple_values(jets, selector):
    return tuple(component.value if selector == 0 else component.first if selector == 1 else component.second for component in jets)


def surface_differential(t, v, zsign=1, radius=1.0):
    """Analytic first and second partial derivatives of the ruled patch.

    Returns a dictionary containing P, P_t, P_v, P_tt, P_tv and P_vv.  The
    calculation uses second-order Taylor jets rather than finite differences.
    """
    if not 0.0 <= v <= 1.0:
        raise ValueError('v must lie in [0, 1]')
    if abs(abs(t) - T_MAX) < 1.0e-12:
        raise ValueError('surface derivatives are singular exactly at the endpoint rulings')
    a_jet, b_jet = _jet_circle_derivatives(t, zsign)

    def blend(selector):
        av = _jet_tuple_values(a_jet, selector)
        bv = _jet_tuple_values(b_jet, selector)
        return tuple(radius * ((1.0 - v) * av[axis] + v * bv[axis]) for axis in range(3))

    a0 = _jet_tuple_values(a_jet, 0)
    b0 = _jet_tuple_values(b_jet, 0)
    a1 = _jet_tuple_values(a_jet, 1)
    b1 = _jet_tuple_values(a_jet.__class__(0), 1) if False else _jet_tuple_values(b_jet, 1)
    p_v = tuple(radius * (b0[axis] - a0[axis]) for axis in range(3))
    p_tv = tuple(radius * (b1[axis] - a1[axis]) for axis in range(3))
    return {
        'P': blend(0),
        'P_t': blend(1),
        'P_v': p_v,
        'P_tt': blend(2),
        'P_tv': p_tv,
        'P_vv': (0.0, 0.0, 0.0),
    }


def first_fundamental_form(t, v, zsign=1):
    d = surface_differential(t, v, zsign, 1.0)
    pt = d['P_t']
    pv = d['P_v']
    return {
        'E': dot3(pt, pt),
        'F': dot3(pt, pv),
        'G': dot3(pv, pv),
    }


def gaussian_curvature(t, v, zsign=1):
    """Numerically evaluate the analytic second-form Gaussian curvature."""
    d = surface_differential(t, v, zsign, 1.0)
    pt = d['P_t']
    pv = d['P_v']
    normal = unit3(cross3(pt, pv))
    first_e = dot3(pt, pt)
    first_f = dot3(pt, pv)
    first_g = dot3(pv, pv)
    second_l = dot3(normal, d['P_tt'])
    second_m = dot3(normal, d['P_tv'])
    second_n = dot3(normal, d['P_vv'])
    denominator = first_e * first_g - first_f * first_f
    return (second_l * second_n - second_m * second_m) / denominator


def area_element(t, v, zsign=1):
    d = surface_differential(t, v, zsign, 1.0)
    return norm3(cross3(d['P_t'], d['P_v']))


# Five-point Gauss-Legendre nodes and weights on [-1, 1].
_GAUSS5_NODES = (
    -0.9061798459386640,
    -0.5384693101056831,
    0.0,
    0.5384693101056831,
    0.9061798459386640,
)
_GAUSS5_WEIGHTS = (
    0.2369268850561891,
    0.4786286704993665,
    0.5688888888888889,
    0.4786286704993665,
    0.2369268850561891,
)


def _gauss_integral(function, lower, upper, panels):
    total = 0.0
    width = (upper - lower) / panels
    for panel in range(panels):
        left = lower + panel * width
        center = left + width * 0.5
        half = width * 0.5
        local = 0.0
        for node, weight in zip(_GAUSS5_NODES, _GAUSS5_WEIGHTS):
            local += weight * function(center + half * node)
        total += local * half
    return total


def surface_area_numeric(radius=1.0, t_panels=160, v_panels=12):
    """Parameter-surface quadrature of both z-signed oloid sheets."""
    def v_integral(t):
        return _gauss_integral(lambda v: area_element(t, v, 1), 0.0, 1.0, v_panels)

    one_sheet = _gauss_integral(v_integral, -T_MAX, T_MAX, t_panels)
    return 2.0 * radius * radius * one_sheet


def simpson_integral(function, lower, upper, intervals=2048):
    if intervals % 2:
        raise ValueError('Simpson integration requires an even interval count')
    h = (upper - lower) / intervals
    total = function(lower) + function(upper)
    odd = 0.0
    even = 0.0
    for index in range(1, intervals):
        value = function(lower + index * h)
        if index % 2:
            odd += value
        else:
            even += value
    return h * (total + 4.0 * odd + 2.0 * even) / 3.0


def elliptic_k_parameter(m):
    """Complete elliptic integral K(m), using parameter (not modulus) m."""
    return simpson_integral(lambda theta: 1.0 / math.sqrt(1.0 - m * math.sin(theta) ** 2), 0.0, math.pi / 2.0)


def elliptic_e_parameter(m):
    """Complete elliptic integral E(m), using parameter (not modulus) m."""
    return simpson_integral(lambda theta: math.sqrt(1.0 - m * math.sin(theta) ** 2), 0.0, math.pi / 2.0)


def volume_closed_form(radius=1.0):
    """Closed-form oloid volume with elliptic parameter m=3/4."""
    m = 0.75
    return radius ** 3 * (2.0 / 3.0) * (2.0 * elliptic_e_parameter(m) + elliptic_k_parameter(m))


def surface_area_closed_form(radius=1.0):
    return SURFACE_AREA_COEFFICIENT * radius * radius


def tangent_plane_frame(t, zsign=1, radius=1.0):
    """Outward tangent-plane frame for the instantaneous rolling generator.

    The normal orientation is chosen so the center of mass (the origin) lies
    on the negative/interior side of the tangent plane.  At the two endpoint
    rulings the supporting tangent cone is not unique, so the one-sided smooth
    sheet limit is used; this is a 1e-7 radian regularization of the crease
    transition and is documented as such.
    """
    if abs(abs(t) - T_MAX) < 1.0e-10:
        t = math.copysign(T_MAX - 1.0e-7, t if t != 0.0 else 1.0)
    a, b = ruling_endpoints(t, zsign, radius)
    ruling = sub3(b, a)
    da = (
        radius * math.cos(t),
        radius * math.sin(t),
        0.0,
    )
    normal = unit3(cross3(ruling, da))
    midpoint = mul3(add3(a, b), 0.5)
    signed_center = -dot3(normal, midpoint)
    if signed_center > 0.0:
        normal = mul3(normal, -1.0)
        signed_center = -signed_center
    ruling_unit = unit3(ruling)
    lateral_direction = unit3(cross3(normal, ruling_unit))
    return {
        'point': midpoint,
        'normal': normal,
        'ruling': ruling_unit,
        'lateral_direction': lateral_direction,
        'center_signed_distance': signed_center,
    }


def rolling_wobble_cycle(radius=1.0, samples_per_patch=121):
    """Quasi-static center-of-mass wobble samples for one complete surface cycle.

    Contact generators are ordered as a closed cycle: z-positive sheet with t
    increasing, followed by the z-negative sheet with t decreasing.  The two
    sheets share the endpoint rulings, making the sequence continuous.  This
    is a tangent-plane rolling model, not a dynamic friction/simulation model.
    """
    if samples_per_patch < 5:
        raise ValueError('at least five samples per patch are required')
    samples = []
    for index in range(samples_per_patch):
        t = -T_MAX + 2.0 * T_MAX * index / (samples_per_patch - 1)
        samples.append((1, t))
    for index in range(samples_per_patch - 2, -1, -1):
        t = -T_MAX + 2.0 * T_MAX * index / (samples_per_patch - 1)
        samples.append((-1, t))

    result = []
    for position, (zsign, t) in enumerate(samples):
        frame = tangent_plane_frame(t, zsign, radius)
        height = -frame['center_signed_distance']
        lateral = dot3(mul3(frame['point'], -1.0), frame['lateral_direction'])
        result.append({
            'phase': position / len(samples),
            'zsign': zsign,
            't': t,
            'height': height,
            'lateral': lateral,
        })
    heights = [sample['height'] for sample in result]
    laterals = [sample['lateral'] for sample in result]
    return {
        'samples': result,
        'height_min': min(heights),
        'height_max': max(heights),
        'height_amplitude': max(heights) - min(heights),
        'lateral_min': min(laterals),
        'lateral_max': max(laterals),
        'lateral_amplitude': max(laterals) - min(laterals),
    }


def _ruling_metric_functions(t, zsign=1):
    """Return f=A'.D, q=A'.D', and f' for the ruling vector D."""
    a_jet, b_jet = _jet_circle_derivatives(t, zsign)
    av = [component.value for component in a_jet]
    bv = [component.value for component in b_jet]
    a1 = [component.first for component in a_jet]
    b1 = [component.first for component in b_jet]
    a2 = [component.second for component in a_jet]
    b2 = [component.second for component in b_jet]
    d = [bv[axis] - av[axis] for axis in range(3)]
    d1 = [b1[axis] - a1[axis] for axis in range(3)]
    d2 = [b2[axis] - a2[axis] for axis in range(3)]
    f = dot3(a1, d)
    q = dot3(a1, d1)
    f_prime = dot3(a2, d) + dot3(a1, d1)
    return f, q, f_prime


def _development_angle_data(t, branch=1):
    """Intrinsic development angles and orientation rate at parameter t.

    If X(t) is the planar image of the circle-A directrix and U(t) is the
    planar ruling vector, write alpha as the signed angle from X' to U.  The
    first fundamental form gives

        cos(alpha) = (A'.D)/(r sqrt(3)),
        theta' = -(A'.D')/(r sqrt(3) sin(alpha)),

    where theta is the absolute ruling angle.  Since alpha' is known from the
    first equation, phi'=theta'-alpha' determines the directrix tangent angle
    phi.  The branch parameter selects the mirror image of the flat net.
    """
    if branch not in (-1, 1):
        raise ValueError('development branch must be +1 or -1')
    length = math.sqrt(3.0)
    f, q, f_prime = _ruling_metric_functions(t, 1)
    cosine = clamp(f / length, -1.0, 1.0)
    alpha = branch * math.acos(cosine)
    sine_alpha = math.sin(alpha)
    if abs(sine_alpha) < 1.0e-12:
        # Endpoint limiting value.  It is finite and vanishes linearly with
        # distance from the endpoint.
        phi_prime = 0.0
        alpha_prime = 0.0
    else:
        theta_prime = -q / (length * sine_alpha)
        alpha_prime = branch * (-(f_prime / length) / math.sqrt(max(1.0e-30, 1.0 - cosine * cosine)))
        phi_prime = theta_prime - alpha_prime
    return {
        'alpha': alpha,
        'phi_prime': phi_prime,
        'f': f,
        'q': q,
        'f_prime': f_prime,
    }


def development_net(samples=241, branch=1, radius=1.0):
    """Compute the intrinsic flat development of one ruled oloid sheet.

    Unlike a hinge unfolding of a triangular approximation, this construction
    integrates the exact first fundamental form of the smooth ruled surface.
    It preserves the metric coefficients E, F and G up to quadrature error.
    The directrix origin and orientation are chosen so X(0)=(0,0) and
    phi(0)=0; rigid placement of the net in the plane is arbitrary.

    The sheet is a cut-open development.  Mirrored copies with branch=+1 and
    branch=-1 make the z-positive and z-negative paper pieces.
    """
    if samples < 25 or samples % 2 == 0:
        raise ValueError('development samples must be odd and at least 25')
    ts = symmetric_parameter_samples(samples)
    angles = []
    rates = []
    for t in ts:
        data = _development_angle_data(t, branch)
        angles.append(data['alpha'])
        rates.append(data['phi_prime'])

    center = samples // 2
    phi = [0.0] * samples
    for index in range(center + 1, samples):
        step = ts[index] - ts[index - 1]
        phi[index] = phi[index - 1] + 0.5 * (rates[index - 1] + rates[index]) * step
    for index in range(center - 1, -1, -1):
        step = ts[index + 1] - ts[index]
        phi[index] = phi[index + 1] - 0.5 * (rates[index] + rates[index + 1]) * step

    x_values = [0.0] * samples
    y_values = [0.0] * samples
    for index in range(center + 1, samples):
        step = ts[index] - ts[index - 1]
        x_values[index] = x_values[index - 1] + 0.5 * (math.cos(phi[index - 1]) + math.cos(phi[index])) * step
        y_values[index] = y_values[index - 1] + 0.5 * (math.sin(phi[index - 1]) + math.sin(phi[index])) * step
    for index in range(center - 1, -1, -1):
        step = ts[index + 1] - ts[index]
        x_values[index] = x_values[index + 1] - 0.5 * (math.cos(phi[index]) + math.cos(phi[index + 1])) * step
        y_values[index] = y_values[index + 1] - 0.5 * (math.sin(phi[index]) + math.sin(phi[index + 1])) * step

    ruling_length_value = math.sqrt(3.0) * radius
    rows = []
    for index, t in enumerate(ts):
        theta = phi[index] + angles[index]
        start = (radius * x_values[index], radius * y_values[index])
        end = (
            start[0] + ruling_length_value * math.cos(theta),
            start[1] + ruling_length_value * math.sin(theta),
        )
        rows.append({
            't': t,
            'alpha': angles[index],
            'phi': phi[index],
            'theta': theta,
            'a': start,
            'b': end,
        })
    return {
        'rows': rows,
        'branch': branch,
        'radius': radius,
        'samples': samples,
        'ruling_length': ruling_length_value,
    }


def development_metric_audit(t, branch=1):
    """Exact local metric residual for the development equations at t.

    The residuals compare the planar coefficients implied by the development
    with the original ruled-surface coefficients.  They should be zero to
    floating-point precision away from endpoint singularities.
    """
    if abs(abs(t) - T_MAX) < 1.0e-9:
        raise ValueError('metric audit is singular exactly at endpoints')
    data = _development_angle_data(t, branch)
    alpha = data['alpha']
    theta_prime = data['phi_prime'] + branch * (-(data['f_prime'] / math.sqrt(3.0)) / math.sqrt(max(1.0e-30, 1.0 - (data['f'] / math.sqrt(3.0)) ** 2)))
    # Recompute theta' directly to avoid any ambiguity in the alpha sign.
    sine_alpha = math.sin(alpha)
    theta_prime = -data['q'] / (math.sqrt(3.0) * sine_alpha)
    f_planar = math.sqrt(3.0) * math.cos(alpha)
    e1_planar = -math.sqrt(3.0) * theta_prime * math.sin(alpha)
    e2_planar = (math.sqrt(3.0) * theta_prime) ** 2
    a_jet, b_jet = _jet_circle_derivatives(t, 1)
    a1 = [component.first for component in a_jet]
    b1 = [component.first for component in b_jet]
    d1 = [b1[axis] - a1[axis] for axis in range(3)]
    return {
        'F_residual': f_planar - data['f'],
        'E_linear_residual': e1_planar - data['q'],
        'E_quadratic_residual': e2_planar - dot3(d1, d1),
    }
