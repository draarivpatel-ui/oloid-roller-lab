"""Indexed watertight mesh utilities for OloidRollerLab.

The generator uses indexed vertices while building geometry, then emits binary
STL triangles.  Every closed part is checked for exact two-manifold edge
pairing before it is written.  Orientation is propagated across adjacent
triangles instead of relying on fragile hand-picked winding order.
"""

import math
import struct
from collections import defaultdict, deque

import oloid_math as om


def sub3(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross3(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm3(a):
    return math.sqrt(dot3(a, a))


def unit3(a):
    length = norm3(a)
    if length == 0.0:
        raise ValueError('zero-length vector cannot be normalized')
    return (a[0] / length, a[1] / length, a[2] / length)


def triangle_normal(a, b, c):
    return unit3(cross3(sub3(b, a), sub3(c, a)))


def signed_tetra_volume(a, b, c):
    return (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    ) / 6.0


class IndexedMesh(object):
    """Position-welded indexed triangle mesh."""

    def __init__(self, weld_digits=9):
        self.vertices = []
        self.faces = []
        self.weld_digits = weld_digits
        self._vertex_map = {}

    def key(self, point):
        return tuple(round(float(component), self.weld_digits) for component in point)

    def add_vertex(self, point):
        key = self.key(point)
        index = self._vertex_map.get(key)
        if index is None:
            index = len(self.vertices)
            self._vertex_map[key] = index
            self.vertices.append(tuple(float(component) for component in point))
        return index

    def add_face(self, a, b, c):
        if len({a, b, c}) != 3:
            raise ValueError('degenerate indexed triangle')
        self.faces.append((a, b, c))

    def add_quad(self, a, b, c, d):
        self.add_face(a, b, c)
        self.add_face(a, c, d)

    def copy_translated_into(self, other, offset):
        mapping = {}
        for index, point in enumerate(self.vertices):
            mapping[index] = other.add_vertex((point[0] + offset[0], point[1] + offset[1], point[2] + offset[2]))
        for a, b, c in self.faces:
            other.add_face(mapping[a], mapping[b], mapping[c])


def undirected_edge_map(faces):
    edges = defaultdict(list)
    for face_index, face in enumerate(faces):
        for a, b in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            edges[tuple(sorted((a, b)))].append(face_index)
    return edges


def validate_closed_manifold(faces, label='mesh'):
    edges = undirected_edge_map(faces)
    bad = {edge: owners for edge, owners in edges.items() if len(owners) != 2}
    if bad:
        examples = list(sorted(bad))[:8]
        raise ValueError('%s is not closed/two-manifold: %d bad edges, examples %r' % (label, len(bad), examples))
    return edges


def _base_edge_sign(face, a, b):
    directed = ((face[0], face[1]), (face[1], face[2]), (face[2], face[0]))
    if (a, b) in directed:
        return 1
    if (b, a) in directed:
        return -1
    raise ValueError('edge is not present in triangle')


def _oriented_face(face, flipped):
    if flipped:
        return (face[0], face[2], face[1])
    return face


def orient_closed_mesh(vertices, faces, label='mesh'):
    """Propagate consistent outward orientation and return oriented faces."""
    edges = validate_closed_manifold(faces, label)
    count = len(faces)
    flipped = [None] * count
    component_id = [None] * count
    positive_edges = {}
    for edge, owners in edges.items():
        first = owners[0]
        positive_edges[edge] = _base_edge_sign(faces[first], edge[0], edge[1])

    components = []
    for seed in range(count):
        if flipped[seed] is not None:
            continue
        component_index = len(components)
        components.append([])
        flipped[seed] = False
        component_id[seed] = component_index
        queue = deque([seed])
        while queue:
            current = queue.popleft()
            components[component_index].append(current)
            current_face = faces[current]
            current_multiplier = -1 if flipped[current] else 1
            for a, b in ((current_face[0], current_face[1]), (current_face[1], current_face[2]), (current_face[2], current_face[0])):
                # Convert this oriented direction back to the unflipped base sign.
                base_current = _base_edge_sign(current_face, a, b)
                actual_current = base_current * current_multiplier
                edge = tuple(sorted((a, b)))
                owners = edges[edge]
                neighbor = owners[0] if owners[1] == current else owners[1]
                base_neighbor = _base_edge_sign(faces[neighbor], a, b)
                required_neighbor_actual = -actual_current
                required_multiplier = required_neighbor_actual // base_neighbor
                required_flip = required_multiplier == -1
                if flipped[neighbor] is None:
                    flipped[neighbor] = required_flip
                    component_id[neighbor] = component_index
                    queue.append(neighbor)
                elif flipped[neighbor] != required_flip:
                    raise ValueError('%s has inconsistent triangle orientation across edge %r' % (label, edge))

    oriented = list(faces)
    volumes = []
    for component_index, face_indices in enumerate(components):
        volume = 0.0
        for face_index in face_indices:
            face = _oriented_face(faces[face_index], flipped[face_index])
            volume += signed_tetra_volume(vertices[face[0]], vertices[face[1]], vertices[face[2]])
        if volume < 0.0:
            for face_index in face_indices:
                flipped[face_index] = not flipped[face_index]
            volume = -volume
        volumes.append(volume)
    for face_index, face in enumerate(faces):
        oriented[face_index] = _oriented_face(face, flipped[face_index])

    # Verify that every shared edge is now traversed in opposite directions.
    directed_count = defaultdict(int)
    for face in oriented:
        for a, b in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            directed_count[(a, b)] += 1
    for edge in edges:
        if directed_count[(edge[0], edge[1])] != 1 or directed_count[(edge[1], edge[0])] != 1:
            raise ValueError('%s orientation audit failed on edge %r' % (label, edge))
    return oriented, volumes, components


def mesh_volume(vertices, faces):
    return sum(signed_tetra_volume(vertices[a], vertices[b], vertices[c]) for a, b, c in faces)


def mesh_surface_area(vertices, faces):
    total = 0.0
    for a, b, c in faces:
        total += 0.5 * norm3(cross3(sub3(vertices[b], vertices[a]), sub3(vertices[c], vertices[a])))
    return total


def mesh_bounds(vertices):
    return tuple(
        (min(point[axis] for point in vertices), max(point[axis] for point in vertices))
        for axis in range(3)
    )


def connected_components(faces):
    parent = list(range(len(faces)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(a, b):
        ra = find(a)
        rb = find(b)
        if ra != rb:
            parent[rb] = ra

    vertex_to_faces = defaultdict(list)
    for index, face in enumerate(faces):
        for vertex in face:
            vertex_to_faces[vertex].append(index)
    for owners in vertex_to_faces.values():
        for other in owners[1:]:
            union(owners[0], other)
    grouped = defaultdict(list)
    for index in range(len(faces)):
        grouped[find(index)].append(index)
    return list(grouped.values())


def mesh_metrics(vertices, faces):
    bounds = mesh_bounds(vertices)
    return {
        'vertices': len(vertices),
        'triangles': len(faces),
        'components': len(connected_components(faces)),
        'surface_area_mm2': mesh_surface_area(vertices, faces),
        'signed_volume_mm3': mesh_volume(vertices, faces),
        'bounds_mm': {
            'x': list(bounds[0]),
            'y': list(bounds[1]),
            'z': list(bounds[2]),
        },
        'size_mm': [bounds[axis][1] - bounds[axis][0] for axis in range(3)],
    }


def write_binary_stl(path, vertices, faces, header_text):
    count = len(faces)
    header = header_text.encode('ascii')[:80].ljust(80, b' ')
    with open(path, 'wb') as output:
        output.write(header)
        output.write(struct.pack('<I', count))
        for a, b, c in faces:
            normal = triangle_normal(vertices[a], vertices[b], vertices[c])
            output.write(struct.pack('<3f', *normal))
            for vertex_index in (a, b, c):
                output.write(struct.pack('<3f', *vertices[vertex_index]))
            output.write(struct.pack('<H', 0))
    expected = 84 + count * 50
    actual = path.stat().st_size if hasattr(path, 'stat') else len(open(path, 'rb').read())
    if actual != expected:
        raise AssertionError('binary STL byte length mismatch')
    return count


def polygon_radius_for_clearance(ideal_radius, segments):
    """Circumradius whose polygon side flats are tangent to the ideal circle."""
    return ideal_radius / math.cos(math.pi / segments)


def circular_loop(center, ideal_radius, segments, clockwise=True):
    direction = -1.0 if clockwise else 1.0
    polygon_radius = polygon_radius_for_clearance(ideal_radius, segments)
    points = []
    angles = []
    for index in range(segments):
        angle = direction * math.tau * index / segments
        angles.append(angle)
        points.append((
            center[0] + polygon_radius * math.cos(angle),
            center[1] + polygon_radius * math.sin(angle),
        ))
    return {'points': points, 'angles': angles, 'center': center, 'ideal_radius': ideal_radius, 'polygon_radius': polygon_radius}
