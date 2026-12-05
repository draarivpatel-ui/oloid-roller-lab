"""Parametric printable solids for OloidRollerLab."""

import math

import oloid_math as om
from meshlib import (
    IndexedMesh,
    circular_loop,
    connected_components,
    mesh_metrics,
    orient_closed_mesh,
    polygon_radius_for_clearance,
)
from planar_triangulate import signed_area, triangulate_face_with_holes

# Default printable scale.  The full oloid is 3r long, 2r wide, and 2r high,
# so the default 28 mm radius produces an 84 x 56 x 56 mm sculpture.
DEFAULT_RADIUS_MM = 28.0
DEFAULT_T_SAMPLES = 193
DEFAULT_V_SAMPLES = 33
SOCKET_SEGMENTS = 64
PIN_SEGMENTS = 64

# Annular snap-fit dimensions in millimetres.  Clearances are radial, not
# diametral; both required clearances exceed the 0.30 mm design floor.
PIN_STEM_RADIUS_MM = 2.20
PIN_BARB_RADIUS_MM = 2.75
PIN_NOSE_RADIUS_MM = 2.10
PIN_INNER_RADIUS_MM = 0.50
PIN_HALF_LENGTH_MM = 4.20
PIN_BARB_CREST_START_MM = 1.80
PIN_BARB_CREST_END_MM = 2.40
PIN_BARB_SHOULDER_END_MM = 3.00
SOCKET_ENTRY_RADIUS_MM = 2.55
SOCKET_GROOVE_RADIUS_MM = 3.10
SOCKET_BOTTOM_RADIUS_MM = 2.45
SOCKET_RIM_DEPTH_MM = 1.10
SOCKET_GROOVE_START_MM = 1.50
SOCKET_TAPER_START_MM = 2.80
SOCKET_TAPER_END_MM = 3.50
SOCKET_DEPTH_MM = 4.80
SOCKET_CONICAL_RELIEF_SLOPE = 0.80
SOCKET_RELIEF_TIP_DEPTH_MM = SOCKET_DEPTH_MM + SOCKET_BOTTOM_RADIUS_MM / SOCKET_CONICAL_RELIEF_SLOPE
SNAP_RADIAL_CLEARANCES_MM = {
    'stem_entry': SOCKET_ENTRY_RADIUS_MM - PIN_STEM_RADIUS_MM,
    'barb_groove': SOCKET_GROOVE_RADIUS_MM - PIN_BARB_RADIUS_MM,
    'nose_bottom': SOCKET_BOTTOM_RADIUS_MM - PIN_NOSE_RADIUS_MM,
}
SNAP_DEFLECTION_MM = PIN_BARB_RADIUS_MM - SOCKET_ENTRY_RADIUS_MM

# The triangular socket layout is mirror-symmetric in x.  This matters because
# the second identical printed half is turned over about the y axis for final
# assembly; the sockets then register exactly.
SOCKET_LAYOUT_FRACTIONS = (
    (-0.32, 0.18),
    (0.32, 0.18),
    (0.0, -0.62),
)


def socket_centers(radius_mm):
    return [(fx * radius_mm, fy * radius_mm) for fx, fy in SOCKET_LAYOUT_FRACTIONS]


def smoothstep(edge0, edge1, value):
    if value <= edge0:
        return 0.0
    if value >= edge1:
        return 1.0
    t = (value - edge0) / (edge1 - edge0)
    return t * t * (3.0 - 2.0 * t)


def cap_loops(radius_mm, t_count, v_count):
    """Detailed and simplified XY boundary loops for the z=0 symmetry cap."""
    ts = om.symmetric_parameter_samples(t_count)
    arc = [tuple(om.surface_point(t, 0.0, 1, radius_mm)[:2]) for t in ts]
    right = [tuple(om.surface_point(ts[-1], j / (v_count - 1), 1, radius_mm)[:2]) for j in range(v_count)]
    left = [tuple(om.surface_point(ts[0], j / (v_count - 1), 1, radius_mm)[:2]) for j in range(v_count)]

    detailed = list(arc)
    right_chain = [len(arc) - 1]
    for j in range(1, v_count):
        right_chain.append(len(detailed))
        detailed.append(right[j])
    left_intermediate = []
    for j in range(v_count - 2, 0, -1):
        left_intermediate.append(len(detailed))
        detailed.append(left[j])
    simplified = list(arc) + [right[-1]]
    if signed_area(detailed) <= 0.0:
        raise ValueError('oloid cap boundary is not counter-clockwise')

    # Chains are detailed-loop index sequences along the two straight endpoint
    # rulings.  They are used to subdivide the simplified triangulation exactly
    # where the curved ruled patch has boundary vertices.
    left_positions = [right_chain[-1]] + left_intermediate + [0]
    return {
        'detailed': detailed,
        'simplified': simplified,
        'right_chain': right_chain,
        'left_chain': left_positions,
        'arc_count': len(arc),
        'apex_simplified_index': len(arc),
    }


def _orient_xy_positive(mesh, face):
    a, b, c = face
    pa = mesh.vertices[a]
    pb = mesh.vertices[b]
    pc = mesh.vertices[c]
    twice_area = (pb[0] - pa[0]) * (pc[1] - pa[1]) - (pb[1] - pa[1]) * (pc[0] - pa[0])
    if twice_area < 0.0:
        return (b, a, c)
    return face


def _subdivide_boundary_edge(mesh, cap_faces, chain, label):
    """Subdivide one simplified straight cap edge through detailed vertices."""
    if len(chain) < 3:
        return
    start = chain[0]
    end = chain[-1]
    matches = []
    for face_index, face in enumerate(cap_faces):
        if start in face and end in face:
            matches.append(face_index)
    if len(matches) != 1:
        raise ValueError('%s boundary edge matched %d triangles' % (label, len(matches)))
    face_index = matches[0]
    original = cap_faces.pop(face_index)
    third_values = [vertex for vertex in original if vertex not in (start, end)]
    if len(third_values) != 1:
        raise ValueError('%s boundary triangle did not have one opposite vertex' % label)
    third = third_values[0]
    for index in range(len(chain) - 1):
        cap_faces.append(_orient_xy_positive(mesh, (chain[index], chain[index + 1], third)))


def _add_curved_patch(mesh, radius_mm, t_count, v_count, zsign):
    ts = om.symmetric_parameter_samples(t_count)
    grid = []
    for t in ts:
        row = []
        for j in range(v_count):
            row.append(mesh.add_vertex(om.surface_point(t, j / (v_count - 1), zsign, radius_mm)))
        grid.append(row)
    for i in range(t_count - 1):
        for j in range(v_count - 1):
            a = grid[i][j]
            b = grid[i + 1][j]
            c = grid[i + 1][j + 1]
            d = grid[i][j + 1]
            def add_patch_face(x, y, z):
                # Ten-micrometre position welding collapses only the measure-zero
                # cusp reversal.  Skip the resulting zero-area parameter artifact;
                # its neighboring triangles already close the seam.
                if len({x, y, z}) == 3:
                    mesh.add_face(x, y, z)

            if i == t_count - 2:
                # At the right endpoint the two z=0 boundary curves meet at b.
                # Use the b-d diagonal so every triangle contains an interior
                # sheet vertex and the z-positive/z-negative patches do not
                # duplicate a coplanar corner triangle.
                add_patch_face(a, b, d)
                add_patch_face(b, c, d)
            else:
                # At the left endpoint the boundary curves meet at a; the a-c
                # diagonal serves the same purpose.  It is also well
                # conditioned throughout the interior of the ruled strip.
                add_patch_face(a, b, c)
                add_patch_face(a, c, d)
    return grid

def _socket_profile():
    return (
        (0.0, SOCKET_ENTRY_RADIUS_MM),
        (SOCKET_RIM_DEPTH_MM, SOCKET_ENTRY_RADIUS_MM),
        (SOCKET_GROOVE_START_MM, SOCKET_GROOVE_RADIUS_MM),
        (SOCKET_TAPER_START_MM, SOCKET_GROOVE_RADIUS_MM),
        (SOCKET_TAPER_END_MM, SOCKET_BOTTOM_RADIUS_MM),
        (SOCKET_DEPTH_MM, SOCKET_BOTTOM_RADIUS_MM),
    )


def _add_socket_cavity(mesh, hole, opening_indices, segments):
    """Attach a blind annular snap socket to a circular opening in the cap."""
    profile = _socket_profile()
    angles = hole['angles']
    center = hole['center']
    rings = [list(opening_indices)]
    for z, ideal_radius in profile[1:]:
        polygon_radius = polygon_radius_for_clearance(ideal_radius, segments)
        ring = []
        for angle in angles:
            ring.append(mesh.add_vertex((
                center[0] + polygon_radius * math.cos(angle),
                center[1] + polygon_radius * math.sin(angle),
                z,
            )))
        rings.append(ring)

    for ring_index in range(len(rings) - 1):
        lower = rings[ring_index]
        upper = rings[ring_index + 1]
        for index in range(segments):
            following = (index + 1) % segments
            mesh.add_quad(lower[index], lower[following], upper[following], upper[index])

    bottom = rings[-1]
    center_index = mesh.add_vertex((center[0], center[1], SOCKET_RELIEF_TIP_DEPTH_MM))
    for index in range(segments):
        following = (index + 1) % segments
        mesh.add_face(bottom[index], bottom[following], center_index)


def build_parametric_oloid_surface(radius_mm=DEFAULT_RADIUS_MM, t_count=DEFAULT_T_SAMPLES, v_count=DEFAULT_V_SAMPLES):
    """Closed full oloid surface without print-split caps or snap sockets."""
    mesh = IndexedMesh(weld_digits=2)
    _add_curved_patch(mesh, radius_mm, t_count, v_count, 1)
    _add_curved_patch(mesh, radius_mm, t_count, v_count, -1)
    oriented, volumes, components = orient_closed_mesh(mesh.vertices, mesh.faces, 'parametric oloid surface')
    mesh.faces = oriented
    return {'mesh': mesh, 'metrics': mesh_metrics(mesh.vertices, mesh.faces), 'component_volumes': volumes}


def build_oloid_half(radius_mm=DEFAULT_RADIUS_MM, t_count=DEFAULT_T_SAMPLES, v_count=DEFAULT_V_SAMPLES, socket_segments=SOCKET_SEGMENTS):
    """Build the z-positive printable half with three blind snap sockets.

    Both physical halves use this same STL.  The oloid has mirror symmetry in
    x, and the socket layout shares that symmetry, so turning one copy over
    about the y axis registers it with the other copy.
    """
    mesh = IndexedMesh(weld_digits=2)
    _add_curved_patch(mesh, radius_mm, t_count, v_count, 1)

    loops = cap_loops(radius_mm, t_count, v_count)
    centers = socket_centers(radius_mm)
    holes = [circular_loop(center, SOCKET_ENTRY_RADIUS_MM, socket_segments, clockwise=True) for center in centers]
    planar_points, planar_faces, planar_area = triangulate_face_with_holes(loops['simplified'], holes)

    planar_mesh_indices = [mesh.add_vertex((point[0], point[1], 0.0)) for point in planar_points]
    detailed_mesh_indices = [mesh.add_vertex((point[0], point[1], 0.0)) for point in loops['detailed']]
    cap_faces = []
    for a, b, c in planar_faces:
        cap_faces.append(_orient_xy_positive(mesh, (planar_mesh_indices[a], planar_mesh_indices[b], planar_mesh_indices[c])))

    right_chain = [detailed_mesh_indices[index] for index in loops['right_chain']]
    left_chain = [detailed_mesh_indices[index] for index in loops['left_chain']]
    _subdivide_boundary_edge(mesh, cap_faces, right_chain, 'right endpoint ruling')
    _subdivide_boundary_edge(mesh, cap_faces, left_chain, 'left endpoint ruling')
    for face in cap_faces:
        mesh.add_face(*face)

    # Hole loops are appended to planar_points in the same order as the input
    # holes.  Their mesh indices form the opening rings for the socket walls.
    hole_start = len(loops['simplified'])
    for hole_number, hole in enumerate(holes):
        opening = []
        for offset in range(socket_segments):
            opening.append(planar_mesh_indices[hole_start + offset])
        _add_socket_cavity(mesh, hole, opening, socket_segments)
        hole_start += socket_segments

    oriented, volumes, components = orient_closed_mesh(mesh.vertices, mesh.faces, 'printable oloid half')
    mesh.faces = oriented
    return {
        'mesh': mesh,
        'metrics': mesh_metrics(mesh.vertices, mesh.faces),
        'component_volumes': volumes,
        'cap_area_mm2': planar_area,
        'socket_centers_mm': centers,
    }


def pin_outer_profile_from_end():
    """Outer radius profile as a function of distance behind one pin nose."""
    return (
        (0.0, PIN_NOSE_RADIUS_MM),
        (0.90, PIN_NOSE_RADIUS_MM),
        (1.20, PIN_STEM_RADIUS_MM),
        (PIN_BARB_CREST_START_MM, PIN_BARB_RADIUS_MM),
        (PIN_BARB_CREST_END_MM, PIN_BARB_RADIUS_MM),
        (PIN_BARB_SHOULDER_END_MM, PIN_STEM_RADIUS_MM),
        (3.30, PIN_STEM_RADIUS_MM),
        (PIN_HALF_LENGTH_MM, PIN_STEM_RADIUS_MM),
    )


def _interpolated_profile_radius(profile, axial_position):
    if axial_position <= profile[0][0]:
        return profile[0][1]
    for index in range(len(profile) - 1):
        z0, r0 = profile[index]
        z1, r1 = profile[index + 1]
        if axial_position <= z1 + 1.0e-12:
            if z1 == z0:
                return r1
            fraction = (axial_position - z0) / (z1 - z0)
            return r0 + (r1 - r0) * fraction
    return profile[-1][1]


def socket_radius_at_depth(depth):
    """Ideal circular socket radius at a depth measured in from the cap plane."""
    if depth > SOCKET_DEPTH_MM:
        return max(0.0, SOCKET_BOTTOM_RADIUS_MM - SOCKET_CONICAL_RELIEF_SLOPE * (depth - SOCKET_DEPTH_MM))
    return _interpolated_profile_radius(_socket_profile(), depth)


def seated_pin_radius_at_socket_depth(depth):
    """Ideal pin radius at a socket depth when the cap planes are fully seated.

    Pin-profile coordinates measure inward from the nose.  At full insertion the
    nose is PIN_HALF_LENGTH_MM deep, so socket depth z corresponds to profile
    coordinate PIN_HALF_LENGTH_MM - z.  Keeping this inversion explicit is the
    axial-timing regression guard for the snap joint.
    """
    if depth < -1.0e-12 or depth > PIN_HALF_LENGTH_MM + 1.0e-12:
        raise ValueError('seated pin radius requested outside the inserted half-pin')
    return _interpolated_profile_radius(pin_outer_profile_from_end(), PIN_HALF_LENGTH_MM - depth)


def _radial_clearance_scan(pullout_shift_mm=0.0, samples=801):
    nose_depth = PIN_HALF_LENGTH_MM - pullout_shift_mm
    if nose_depth <= 0.0:
        raise ValueError('pullout shift exceeds the inserted pin length')
    minimum = float('inf')
    minimum_depth = 0.0
    for index in range(samples):
        depth = nose_depth * index / (samples - 1)
        # After an outward shift, material now at depth z came from z+shift in
        # the seated state.  Convert that shifted seated depth back to the
        # nose-relative pin profile coordinate.
        source_depth = depth + pullout_shift_mm
        pin_radius = _interpolated_profile_radius(pin_outer_profile_from_end(), PIN_HALF_LENGTH_MM - source_depth)
        clearance = socket_radius_at_depth(depth) - pin_radius
        if clearance < minimum:
            minimum = clearance
            minimum_depth = depth
    return minimum, minimum_depth


def socket_fit_audit():
    barb_socket_interval = (
        PIN_HALF_LENGTH_MM - PIN_BARB_CREST_END_MM,
        PIN_HALF_LENGTH_MM - PIN_BARB_CREST_START_MM,
    )
    groove_interval = (SOCKET_GROOVE_START_MM, SOCKET_TAPER_START_MM)
    axial_overlap = min(barb_socket_interval[1], groove_interval[1]) - max(barb_socket_interval[0], groove_interval[0])
    seated_clearance, seated_clearance_depth = _radial_clearance_scan(0.0)
    first_contact_shift = None
    for step in range(1, 1001):
        shift = 0.80 * step / 1000.0
        clearance, _depth = _radial_clearance_scan(shift, samples=241)
        if clearance <= 0.0:
            first_contact_shift = shift
            break
    pin_wall_values = [radius - PIN_INNER_RADIUS_MM for _z, radius in pin_outer_profile_from_end()]
    return {
        'radial_clearances_mm': dict(SNAP_RADIAL_CLEARANCES_MM),
        'minimum_radial_clearance_mm': min(SNAP_RADIAL_CLEARANCES_MM.values()),
        'nominal_barb_deflection_mm': SNAP_DEFLECTION_MM,
        'socket_depth_mm': SOCKET_DEPTH_MM,
        'socket_conical_relief_slope': SOCKET_CONICAL_RELIEF_SLOPE,
        'socket_relief_tip_depth_mm': SOCKET_RELIEF_TIP_DEPTH_MM,
        'pin_half_length_mm': PIN_HALF_LENGTH_MM,
        'bottom_travel_clearance_mm': SOCKET_DEPTH_MM - PIN_HALF_LENGTH_MM,
        'pin_inner_radius_mm': PIN_INNER_RADIUS_MM,
        'pin_minimum_wall_mm': min(pin_wall_values),
        'pin_stem_wall_mm': PIN_STEM_RADIUS_MM - PIN_INNER_RADIUS_MM,
        'pin_nose_wall_mm': PIN_NOSE_RADIUS_MM - PIN_INNER_RADIUS_MM,
        'barb_crest_distance_from_nose_mm': [PIN_BARB_CREST_START_MM, PIN_BARB_CREST_END_MM],
        'socket_groove_interval_mm': [SOCKET_GROOVE_START_MM, SOCKET_TAPER_START_MM],
        'seated_barb_socket_interval_mm': [barb_socket_interval[0], barb_socket_interval[1]],
        'seated_barb_groove_axial_overlap_mm': axial_overlap,
        'barb_pullout_travel_to_groove_shoulder_mm': barb_socket_interval[0] - SOCKET_GROOVE_START_MM,
        'retention_radial_overlap_at_entry_shoulder_mm': SNAP_DEFLECTION_MM,
        'seated_minimum_radial_clearance_mm': seated_clearance,
        'seated_minimum_radial_clearance_depth_mm': seated_clearance_depth,
        'pullout_shift_to_first_contact_mm': first_contact_shift,
    }


def build_revolved_profile(profile, segments=PIN_SEGMENTS, offset=(0.0, 0.0, 0.0)):
    """Revolve a closed simple (z,r) profile around the z axis."""
    mesh = IndexedMesh()
    rings = []
    for z, radius in profile:
        ring = []
        for index in range(segments):
            angle = math.tau * index / segments
            ring.append(mesh.add_vertex((
                offset[0] + radius * math.cos(angle),
                offset[1] + radius * math.sin(angle),
                offset[2] + z,
            )))
        rings.append(ring)
    profile_count = len(rings)
    for profile_index in range(profile_count):
        following_profile = (profile_index + 1) % profile_count
        for index in range(segments):
            following = (index + 1) % segments
            mesh.add_quad(
                rings[profile_index][index],
                rings[profile_index][following],
                rings[following_profile][following],
                rings[following_profile][index],
            )
    return mesh


def snap_pin_profile():
    """Closed radial profile for a hollow double-ended annular snap pin."""
    length = 2.0 * PIN_HALF_LENGTH_MM
    outer_from_end = pin_outer_profile_from_end()
    outer = [(z, radius) for z, radius in outer_from_end]
    for u, radius in reversed(outer_from_end[:-1]):
        outer.append((length - u, radius))
    inner = [(length - z, PIN_INNER_RADIUS_MM) for z, _radius in outer]
    return outer + inner


def build_snap_pin(offset=(0.0, 0.0, 0.0), segments=PIN_SEGMENTS):
    mesh = build_revolved_profile(snap_pin_profile(), segments, offset)
    oriented, volumes, components = orient_closed_mesh(mesh.vertices, mesh.faces, 'annular snap pin')
    mesh.faces = oriented
    return {'mesh': mesh, 'metrics': mesh_metrics(mesh.vertices, mesh.faces), 'component_volumes': volumes}


def build_snap_pin_plate(count=3, spacing_mm=12.0, segments=PIN_SEGMENTS):
    if count < 1:
        raise ValueError('pin plate count must be positive')
    combined = IndexedMesh()
    for index in range(count):
        pin_mesh = build_revolved_profile(snap_pin_profile(), segments, (index * spacing_mm, 0.0, 0.0))
        pin_mesh.copy_translated_into(combined, (0.0, 0.0, 0.0))
    oriented, volumes, components = orient_closed_mesh(combined.vertices, combined.faces, 'snap pin print plate')
    combined.faces = oriented
    return {'mesh': combined, 'metrics': mesh_metrics(combined.vertices, combined.faces), 'component_volumes': volumes}


def build_display_cradle(radius_mm=DEFAULT_RADIUS_MM, nx=49, ny=33):
    """Build a one-piece heightfield tabletop display cradle.

    The top is a smooth transverse valley with raised end zones.  Because the
    entire solid is a graph z=h(x,y) over a rectangular footprint, it has a
    flat print datum and no unsupported cavities.
    """
    if nx < 5 or ny < 5:
        raise ValueError('cradle grid resolution is too low')
    length = max(100.0, 3.6 * radius_mm)
    width = max(58.0, 2.1 * radius_mm)
    base_height = 4.0

    def height_at(x, y):
        side = abs(y) / (width * 0.5)
        end = abs(x) / (length * 0.5)
        valley_rise = 6.5 * side ** 1.7
        end_stop = 4.5 * smoothstep(0.68, 0.94, end)
        center_dimple = -0.55 * math.exp(-((x / (0.22 * length)) ** 2 + (y / (0.18 * width)) ** 2))
        return base_height + valley_rise + end_stop + center_dimple

    mesh = IndexedMesh()
    top = []
    bottom = []
    for ix in range(nx):
        x = -length * 0.5 + length * ix / (nx - 1)
        top_row = []
        bottom_row = []
        for iy in range(ny):
            y = -width * 0.5 + width * iy / (ny - 1)
            top_row.append(mesh.add_vertex((x, y, height_at(x, y))))
            bottom_row.append(mesh.add_vertex((x, y, 0.0)))
        top.append(top_row)
        bottom.append(bottom_row)

    for ix in range(nx - 1):
        for iy in range(ny - 1):
            mesh.add_quad(top[ix][iy], top[ix + 1][iy], top[ix + 1][iy + 1], top[ix][iy + 1])
            mesh.add_quad(bottom[ix][iy], bottom[ix][iy + 1], bottom[ix + 1][iy + 1], bottom[ix + 1][iy])

    for ix in range(nx - 1):
        mesh.add_quad(bottom[ix][0], bottom[ix + 1][0], top[ix + 1][0], top[ix][0])
        mesh.add_quad(bottom[ix + 1][ny - 1], bottom[ix][ny - 1], top[ix][ny - 1], top[ix + 1][ny - 1])
    for iy in range(ny - 1):
        mesh.add_quad(bottom[0][iy + 1], bottom[0][iy], top[0][iy], top[0][iy + 1])
        mesh.add_quad(bottom[nx - 1][iy], bottom[nx - 1][iy + 1], top[nx - 1][iy + 1], top[nx - 1][iy])

    oriented, volumes, components = orient_closed_mesh(mesh.vertices, mesh.faces, 'display cradle')
    mesh.faces = oriented
    return {
        'mesh': mesh,
        'metrics': mesh_metrics(mesh.vertices, mesh.faces),
        'component_volumes': volumes,
        'length_mm': length,
        'width_mm': width,
    }
