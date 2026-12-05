"""Complete deterministic verification suite for OloidRollerLab.

Uses only the Python standard library.  Run from the project root with:
    python3 -m unittest
"""

import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / 'cad'
STL = ROOT / 'stl'
sys.path.insert(0, str(CAD))

import oloid_math as om
import oloid_parts as op
from meshlib import mesh_metrics

RADIUS = op.DEFAULT_RADIUS_MM
TWO_PI = 2.0 * math.pi


def read_binary_stl(path):
    data = path.read_bytes()
    if len(data) < 84 or (len(data) - 84) % 50:
        raise AssertionError(path.name + ': invalid binary STL byte length')
    declared = struct.unpack('<I', data[80:84])[0]
    if declared != (len(data) - 84) // 50:
        raise AssertionError(path.name + ': triangle count does not match byte length')
    triangles = []
    offset = 84
    for _ in range(declared):
        normal = struct.unpack_from('<3f', data, offset)
        offset += 12
        vertices = []
        for _ in range(3):
            vertices.append(struct.unpack_from('<3f', data, offset))
            offset += 12
        attribute = struct.unpack_from('<H', data, offset)[0]
        offset += 2
        triangles.append({'normal': normal, 'vertices': vertices, 'attribute': attribute})
    return {'data': data, 'count': declared, 'triangles': triangles, 'header': data[:80]}


def sub3(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def cross3(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm3(a):
    return math.sqrt(sum(x * x for x in a))


def signed_volume(vertices):
    a, b, c = vertices
    return (a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0


def stl_volume(mesh):
    return sum(signed_volume(triangle['vertices']) for triangle in mesh['triangles'])


def stl_area(mesh):
    total = 0.0
    for triangle in mesh['triangles']:
        a, b, c = triangle['vertices']
        total += 0.5 * norm3(cross3(sub3(b, a), sub3(c, a)))
    return total


def stl_bounds(mesh):
    points = [vertex for triangle in mesh['triangles'] for vertex in triangle['vertices']]
    return tuple((min(p[i] for p in points), max(p[i] for p in points)) for i in range(3))


def edge_incidence(mesh):
    edges = {}
    for triangle in mesh['triangles']:
        vertices = triangle['vertices']
        for index in range(3):
            edge = tuple(sorted((vertices[index], vertices[(index + 1) % 3])))
            edges[edge] = edges.get(edge, 0) + 1
    return edges


def clipped_over45_area(vertices, z_gate=0.25):
    a, b, c = vertices
    geometric = cross3(sub3(b, a), sub3(c, a))
    length = norm3(geometric)
    if length == 0.0:
        return 0.0
    normal = tuple(component / length for component in geometric)
    horizontal = math.hypot(normal[0], normal[1])
    overhang_angle = math.degrees(math.atan2(-normal[2], horizontal))
    if overhang_angle <= 45.0 + 1.0e-9:
        return 0.0

    clipped = []
    for index, point in enumerate(vertices):
        following = vertices[(index + 1) % 3]
        point_inside = point[2] >= z_gate
        following_inside = following[2] >= z_gate
        if point_inside:
            clipped.append(point)
        if point_inside != following_inside:
            fraction = (z_gate - point[2]) / (following[2] - point[2])
            clipped.append(tuple(point[axis] + (following[axis] - point[axis]) * fraction for axis in range(3)))
    if len(clipped) < 3:
        return 0.0
    area = 0.0
    origin = clipped[0]
    for index in range(1, len(clipped) - 1):
        area += 0.5 * norm3(cross3(sub3(clipped[index], origin), sub3(clipped[index + 1], origin)))
    return area


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ExactGeometryTests(unittest.TestCase):
    def test_ruling_length_is_constant(self):
        worst = 0.0
        for index in range(73):
            t = -om.T_MAX + (index + 0.17) * 2 * om.T_MAX / 73
            worst = max(worst, abs(om.ruling_length(t, RADIUS) - math.sqrt(3) * RADIUS))
        self.assertLess(worst, 2e-11 * RADIUS)

    def test_exact_surface_area_and_volume_scaling(self):
        self.assertAlmostEqual(om.surface_area_closed_form(2.5), 4 * math.pi * 2.5 ** 2, places=12)
        coefficient = om.volume_closed_form(1.0)
        self.assertAlmostEqual(coefficient, om.VOLUME_COEFFICIENT, places=10)
        self.assertAlmostEqual(om.volume_closed_form(2.0), coefficient * 8.0, places=8)

    def test_zero_gaussian_curvature(self):
        samples = [(-1.75, 0.23), (-0.9, 0.55), (-0.2, 0.82), (0.45, 0.38), (1.85, 0.7)]
        for t, v in samples:
            self.assertLess(abs(om.gaussian_curvature(t, v, 1)), 1e-11)
            self.assertLess(abs(om.gaussian_curvature(t, v, -1)), 1e-11)

    def test_development_metric_is_exact_to_machine_precision(self):
        for t in (-1.9, -0.75, 0.0, 0.8, 1.9):
            audit = om.development_metric_audit(t)
            self.assertLess(abs(audit['F_residual']), 2e-13)
            self.assertLess(abs(audit['E_linear_residual']), 2e-13)
            self.assertLess(abs(audit['E_quadratic_residual']), 2e-12)
        net = om.development_net(121, 1, 2.0)
        self.assertEqual(len(net['rows']), 121)
        for row in net['rows'][::11]:
            length = math.dist(row['a'], row['b'])
            self.assertAlmostEqual(length, math.sqrt(3) * 2.0, places=12)

    def test_mesh_area_and_volume_converge_to_exact_values(self):
        built = op.build_parametric_oloid_surface(RADIUS, op.DEFAULT_T_SAMPLES, op.DEFAULT_V_SAMPLES)
        metrics = built['metrics']
        exact_area = 4 * math.pi * RADIUS ** 2
        exact_volume = om.VOLUME_COEFFICIENT * RADIUS ** 3
        self.assertLess(abs(metrics['surface_area_mm2'] - exact_area) / exact_area, 0.004)
        self.assertLess(abs(metrics['signed_volume_mm3'] - exact_volume) / exact_volume, 0.004)
        self.assertEqual(metrics['components'], 1)

    def test_rolling_wobble_path_is_deterministic_and_bounded(self):
        wobble = om.rolling_wobble_cycle(1.0, 241)
        self.assertAlmostEqual(wobble['height_max'], 0.75, delta=2e-3)
        self.assertAlmostEqual(wobble['height_min'], math.sqrt(0.5), delta=3e-3)
        self.assertGreater(wobble['height_amplitude'], 0.02)
        self.assertGreater(wobble['lateral_amplitude'], 0.05)
        first = wobble['samples'][0]
        last = wobble['samples'][-1]
        self.assertAlmostEqual(first['height'], last['height'], places=9)
        self.assertAlmostEqual(abs(first['lateral']), abs(last['lateral']), places=9)


class BinaryStlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meshes = {path.name: read_binary_stl(path) for path in sorted(STL.glob('*.stl'))}
        cls.metadata = json.loads((CAD / 'dimensions.json').read_text())

    def test_required_files_exist(self):
        expected = {
            'oloid_half_a.stl', 'oloid_half_b.stl', 'oloid_full_reference.stl',
            'snap_pin.stl', 'snap_pins_x3.stl', 'display_cradle.stl'
        }
        self.assertEqual(set(self.meshes), expected)

    def test_binary_stl_structure_normals_and_watertightness(self):
        for name, mesh in self.meshes.items():
            with self.subTest(name=name):
                self.assertEqual(len(mesh['data']), 84 + mesh['count'] * 50)
                self.assertTrue(all(triangle['attribute'] == 0 for triangle in mesh['triangles']))
                edges = edge_incidence(mesh)
                self.assertTrue(edges, name)
                self.assertTrue(all(count == 2 for count in edges.values()), name + ' has non-manifold edges')
                minimum_area = float('inf')
                for triangle in mesh['triangles']:
                    a, b, c = triangle['vertices']
                    geometric = cross3(sub3(b, a), sub3(c, a))
                    twice_area = norm3(geometric)
                    self.assertGreater(twice_area, 2e-8, name + ' has a degenerate triangle')
                    minimum_area = min(minimum_area, twice_area / 2)
                    alignment = sum(triangle['normal'][axis] * geometric[axis] / twice_area for axis in range(3))
                    self.assertGreater(alignment, 0.99, name + ' has an inverted STL normal')
                self.assertGreater(minimum_area, 1e-8)

    def test_positive_volumes_bounds_and_print_datums(self):
        for name, mesh in self.meshes.items():
            with self.subTest(name=name):
                self.assertGreater(stl_volume(mesh), 0.0)
                bounds = stl_bounds(mesh)
                sizes = [bounds[axis][1] - bounds[axis][0] for axis in range(3)]
                self.assertLessEqual(sizes[0], 180.0 + 1e-6)
                self.assertLessEqual(sizes[1], 180.0 + 1e-6)
                if name != 'oloid_full_reference.stl':
                    self.assertAlmostEqual(bounds[2][0], 0.0, places=5, msg=name + ' does not sit on z=0')
                    over45_area = sum(clipped_over45_area(triangle['vertices']) for triangle in mesh['triangles'])
                    self.assertAlmostEqual(0.0, over45_area, places=6)

    def test_full_reference_area_volume_and_byte_metrics_match_metadata(self):
        metadata_artifacts = {item['filename']: item for item in self.metadata['artifacts']}
        for name, mesh in self.meshes.items():
            with self.subTest(name=name):
                item = metadata_artifacts[name]
                self.assertEqual(mesh['count'], item['triangles'])
                self.assertEqual(len(mesh['data']), item['bytes'])
                self.assertEqual(sha256(STL / name), item['sha256'])
        full = self.meshes['oloid_full_reference.stl']
        exact_area = 4 * math.pi * RADIUS ** 2
        exact_volume = om.VOLUME_COEFFICIENT * RADIUS ** 3
        self.assertLess(abs(stl_area(full) - exact_area) / exact_area, 0.004)
        self.assertLess(abs(stl_volume(full) - exact_volume) / exact_volume, 0.004)

    def test_half_files_are_intentionally_identical(self):
        a = (STL / 'oloid_half_a.stl').read_bytes()
        b = (STL / 'oloid_half_b.stl').read_bytes()
        self.assertEqual(a, b)
        self.assertTrue(self.metadata['half_files_byte_identical'])

    def test_snap_clearance_bounds(self):
        fit = self.metadata['snap_fit']
        clearances = fit['radial_clearances_mm']
        self.assertGreaterEqual(fit['minimum_radial_clearance_mm'], 0.30)
        self.assertGreaterEqual(clearances['stem_entry'], 0.35 - 1e-9)
        self.assertGreaterEqual(clearances['barb_groove'], 0.35 - 1e-9)
        self.assertGreaterEqual(clearances['nose_bottom'], 0.35 - 1e-9)
        self.assertGreater(fit['nominal_barb_deflection_mm'], 0.10)
        self.assertGreaterEqual(fit['bottom_travel_clearance_mm'], 0.50)
        self.assertAlmostEqual(op.SOCKET_ENTRY_RADIUS_MM - op.PIN_STEM_RADIUS_MM, clearances['stem_entry'], places=9)

    def test_snap_barb_seats_in_groove_with_positive_pullout_retention(self):
        # Independent axial-timing regression.  Pin-profile coordinates measure
        # behind the nose, while socket coordinates measure inward from the cap
        # plane.  At the 4.2 mm full-insertion depth those coordinates are
        # inverted: socket z = 4.2 - nose-relative u.  The 1.8-2.4 mm crest
        # therefore seats at socket z 1.8-2.4 mm, fully inside the 1.5-2.8 mm
        # groove, rather than remaining in the entry throat.
        pin_half_length = 4.2
        crest_from_nose = (1.8, 2.4)
        groove = (1.5, 2.8)
        seated = (pin_half_length - crest_from_nose[1], pin_half_length - crest_from_nose[0])
        overlap = min(seated[1], groove[1]) - max(seated[0], groove[0])
        free_pullout_travel = seated[0] - groove[0]
        self.assertAlmostEqual(seated[0], 1.8, places=12)
        self.assertAlmostEqual(seated[1], 2.4, places=12)
        self.assertAlmostEqual(overlap, 0.6, places=12)
        self.assertGreaterEqual(overlap, 0.5)
        self.assertAlmostEqual(free_pullout_travel, 0.3, places=12)
        self.assertGreater(free_pullout_travel, 0.0)

        fit = self.metadata['snap_fit']
        self.assertEqual(fit['barb_crest_distance_from_nose_mm'], [1.8, 2.4])
        self.assertEqual(fit['socket_groove_interval_mm'], [1.5, 2.8])
        self.assertAlmostEqual(fit['seated_barb_socket_interval_mm'][0], seated[0], places=9)
        self.assertAlmostEqual(fit['seated_barb_socket_interval_mm'][1], seated[1], places=9)
        self.assertAlmostEqual(fit['seated_barb_groove_axial_overlap_mm'], overlap, places=9)
        self.assertGreaterEqual(fit['seated_minimum_radial_clearance_mm'], 0.30)
        self.assertGreater(fit['pullout_shift_to_first_contact_mm'], free_pullout_travel)
        self.assertLess(fit['pullout_shift_to_first_contact_mm'], 0.80)
        self.assertGreaterEqual(fit['retention_radial_overlap_at_entry_shoulder_mm'], 0.20 - 1e-9)

        pin_mesh = self.meshes['snap_pin.stl']
        for z, expected_outer_radius in (
            (1.8, 2.75), (2.4, 2.75), (3.0, 2.20),
            (5.4, 2.20), (6.0, 2.75), (6.6, 2.75),
        ):
            radii = [
                math.hypot(x, y)
                for triangle in pin_mesh['triangles']
                for x, y, vertex_z in triangle['vertices']
                if abs(vertex_z - z) < 0.002
            ]
            self.assertTrue(radii, 'missing pin profile ring at z %.2f' % z)
            self.assertAlmostEqual(max(radii), expected_outer_radius, places=4)

    def test_snap_pin_mesh_minimum_wall_is_at_least_one_point_five_mm(self):
        mesh = self.meshes['snap_pin.stl']
        radii_by_z = {}
        for triangle in mesh['triangles']:
            for x, y, z in triangle['vertices']:
                key = round(z, 4)
                radii_by_z.setdefault(key, []).append(math.hypot(x, y))
        walls = []
        for z, radii in sorted(radii_by_z.items()):
            self.assertGreaterEqual(len(radii), 20, 'incomplete pin ring at z %.4f' % z)
            walls.append((z, max(radii) - min(radii)))
        minimum_wall = min(wall for _z, wall in walls)
        self.assertGreaterEqual(minimum_wall, 1.5 - 2e-5)
        self.assertAlmostEqual(self.metadata['snap_fit']['pin_minimum_wall_mm'], 1.6, places=6)
        self.assertAlmostEqual(self.metadata['snap_fit']['pin_stem_wall_mm'], 1.7, places=6)

    def test_generator_is_deterministic(self):
        before = {name: sha256(path) for name, path in ((p.name, p) for p in STL.glob('*.stl'))}
        with tempfile.TemporaryDirectory() as temporary:
            subprocess.run(
                [sys.executable, str(CAD / 'generate_oloid.py'), '--output-dir', temporary],
                cwd=str(ROOT), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30,
            )
            for name, original_hash in before.items():
                self.assertEqual(sha256(Path(temporary) / name), original_hash, name + ' is not byte deterministic')


class OfflineStudioTests(unittest.TestCase):
    def test_offline_html_assets_and_csp(self):
        html = (ROOT / 'index.html').read_text()
        self.assertIn("connect-src 'none'", html)
        self.assertIn('src/oloid-math.js', html)
        self.assertIn('src/app.js', html)
        social_root = 'https' + '://' + 'aariv.xyz/oloid-roller-lab/'
        allowed_social_urls = {social_root, social_root + 'docs/og-preview.png'}
        canonical_tag = '<link rel="canonical" href="' + social_root + '" />'
        self.assertIn(canonical_tag, html)
        social_meta = re.findall(r'<meta\s+(?:property="og:|name="twitter:)[^>]*>', html)
        html_without_social_meta = html.replace(canonical_tag, '', 1)
        social_url_pattern = re.compile('https?' + '://' + r'[^"\']+')
        for tag in social_meta:
            for url in social_url_pattern.findall(tag):
                self.assertIn(url, allowed_social_urls)
            html_without_social_meta = html_without_social_meta.replace(tag, '', 1)
        self.assertNotRegex(html_without_social_meta, r'https?://(?!www\.w3\.org/2000/svg)')
        self.assertNotIn('cdn', html.lower().replace('no cdn', ''))
        for asset in ['styles.css', 'src/oloid-math.js', 'src/app.js']:
            self.assertTrue((ROOT / asset).is_file(), asset)
        scripts = re.findall(r'<script[^>]+src="([^"]+)"', html)
        self.assertTrue(scripts)
        self.assertTrue(all(script.startswith('./') for script in scripts))

    def test_social_preview_card_metadata_and_png(self):
        html = (ROOT / 'index.html').read_text()
        social_root = 'https' + '://' + 'aariv.xyz/oloid-roller-lab/'
        expected_tags = [
            '<meta property="og:title" content="OloidRollerLab">',
            '<meta property="og:description" content="A local-only developable rolling-sculpture studio and printable oloid CAD kit.">',
            '<meta property="og:url" content="' + social_root + '">',
            '<meta property="og:image" content="' + social_root + 'docs/og-preview.png">',
            '<meta name="twitter:card" content="summary_large_image">',
            '<meta name="twitter:image" content="' + social_root + 'docs/og-preview.png">',
        ]
        for tag in expected_tags:
            self.assertIn(tag, html)
        data = (ROOT / 'docs' / 'og-preview.png').read_bytes()
        self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'))
        self.assertEqual(data[12:16], b'IHDR')
        width, height = struct.unpack('>II', data[16:24])
        self.assertEqual((1200, 630), (width, height))
        self.assertEqual(8, data[24])
        self.assertEqual(2, data[25])

    def test_browser_studio_boots_and_selftest_passes(self):
        chrome = Path(os.environ.get('CHROME_PATH', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'))
        if not chrome.is_file():
            self.skipTest('headless Chrome is not installed or CHROME_PATH points to a missing file')
        with tempfile.TemporaryDirectory() as profile:
            result = subprocess.run(
                [str(chrome), '--headless', '--disable-gpu', '--no-first-run',
                 '--user-data-dir=' + profile, '--virtual-time-budget=1800',
                 '--dump-dom', 'file://' + str(ROOT / 'index.html')],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20,
            )
        self.assertEqual(result.returncode, 0, result.stderr[-1000:])
        self.assertIn('PASS', result.stdout)
        self.assertIn('Start 30-second demo', result.stdout)
        self.assertIn('Export deterministic SVG net', result.stdout)

    def test_mobile_touch_and_reduced_motion_hardening_are_present(self):
        css = (ROOT / 'styles.css').read_text()
        app = (ROOT / 'src/app.js').read_text()
        self.assertIn('touch-action: pan-y', css)
        self.assertIn('@media (prefers-reduced-motion: reduce)', css)
        self.assertIn("prefers-reduced-motion: reduce", app)
        self.assertIn('running: !prefersReducedMotion', app)

    def test_svg_export_is_deterministic_in_source(self):
        app = (ROOT / 'src/app.js').read_text()
        mathjs = (ROOT / 'src/oloid-math.js').read_text()
        self.assertIn('makeNetSvg', app)
        self.assertIn('toFixed(4)', app)
        self.assertIn('oloid_net_r', app)
        self.assertIn('developmentNet', mathjs)
        self.assertNotIn('Math.random', app + mathjs)
        self.assertNotIn('Date.now', app + mathjs)


class DocumentationAndReferenceTests(unittest.TestCase):
    def test_required_documents_exist_and_are_honest(self):
        license_text = (ROOT / 'LICENSE').read_text()
        self.assertIn('MIT License', license_text)
        self.assertIn('Copyright (c) 2026 Aariv Patel', license_text)
        for name in ['README.md', 'INSTRUCTABLES_WORKSHEET.md']:
            path = ROOT / name
            self.assertTrue(path.is_file(), name)
            text = path.read_text()
            self.assertIn('CAD-render-only', text)
            self.assertNotIn('/' + 'Users/', text)
            self.assertNotRegex(text.lower(), r'\b(i|we) (printed|measured|photographed|tested) (the|this|it|on)\b')
            self.assertNotRegex(text, r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
        worksheet = (ROOT / 'INSTRUCTABLES_WORKSHEET.md').read_text()
        self.assertIn('[INSERT REAL PHOTO', worksheet)
        self.assertIn('Do not claim placeholder', worksheet)

    def test_no_hardcoded_local_paths_or_external_dependencies(self):
        for relative in ['README.md', 'INSTRUCTABLES_WORKSHEET.md', 'index.html', 'styles.css',
                         'src/app.js', 'src/oloid-math.js', 'cad/generate_oloid.py',
                         'cad/oloid_math.py', 'cad/oloid_parts.py', 'cad/meshlib.py']:
            text = (ROOT / relative).read_text()
            self.assertNotIn('/' + 'Users/', text, relative)
            self.assertNotIn('pip install', text, relative)

    def test_openscad_reference_is_parametric_and_self_contained(self):
        text = (CAD / 'oloid_reference.scad').read_text()
        self.assertIn('r = 28', text)
        self.assertIn('polyhedron', text)
        self.assertIn('socketed_half_reference', text)
        self.assertIn('cradle_reference', text)
        self.assertNotRegex(text, r'^\s*(use|include)\s*<', )

    def test_dimensions_metadata_is_honest_and_deterministic(self):
        metadata = json.loads((CAD / 'dimensions.json').read_text())
        self.assertTrue(metadata['deterministic'])
        self.assertEqual(metadata['units'], 'mm')
        self.assertEqual(metadata['parameters']['radius_mm'], RADIUS)
        self.assertIn('No physical print result is claimed', metadata['assembly_note'])
        self.assertEqual(metadata['exact_geometry']['surface_area_formula'], '4*pi*r^2')


if __name__ == '__main__':
    unittest.main()
