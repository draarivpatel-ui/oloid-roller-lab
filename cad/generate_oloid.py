#!/usr/bin/env python3
"""Generate deterministic watertight binary STL files for OloidRollerLab.

Pure Python standard library only.  All dimensions are millimetres.  The
default radius is 28 mm, producing an 84 x 56 x 56 mm oloid that fits easily
inside a 180 x 180 mm print-bed footprint.
"""

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

CAD_DIR = Path(__file__).resolve().parent
if str(CAD_DIR) not in sys.path:
    sys.path.insert(0, str(CAD_DIR))

import oloid_math as om
import oloid_parts as op
from meshlib import mesh_metrics, write_binary_stl

PROJECT_ROOT = CAD_DIR.parent
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / 'stl'
MAX_BED_DIMENSION_MM = 180.0


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def validate_bed_fit(name, metrics):
    size = metrics['size_mm']
    if size[0] > MAX_BED_DIMENSION_MM + 1.0e-9 or size[1] > MAX_BED_DIMENSION_MM + 1.0e-9:
        raise ValueError('%s exceeds the 180 x 180 mm bed footprint: %r' % (name, size))


def write_part(output_dir, filename, header, built):
    path = output_dir / filename
    vertices = built['mesh'].vertices
    faces = built['mesh'].faces
    metrics = mesh_metrics(vertices, faces)
    if metrics['signed_volume_mm3'] <= 0.0:
        raise AssertionError(filename + ' has non-positive signed volume')
    validate_bed_fit(filename, metrics)
    triangles = write_binary_stl(path, vertices, faces, header)
    if triangles != metrics['triangles']:
        raise AssertionError(filename + ' triangle count mismatch after write')
    metrics['sha256'] = sha256_file(path)
    metrics['bytes'] = path.stat().st_size
    metrics['filename'] = filename
    return metrics


def generate(radius_mm=op.DEFAULT_RADIUS_MM, t_count=op.DEFAULT_T_SAMPLES, v_count=op.DEFAULT_V_SAMPLES, output_dir=DEFAULT_OUTPUT_DIR):
    if radius_mm < 24.0:
        raise ValueError('radius must be at least 24 mm so the snap sockets fit inside the cap')
    if 3.0 * radius_mm > MAX_BED_DIMENSION_MM:
        raise ValueError('radius too large: full oloid length 3r exceeds the 180 mm bed limit')
    if t_count < 49 or t_count % 2 == 0:
        raise ValueError('t_count must be odd and at least 49')
    if v_count < 9:
        raise ValueError('v_count must be at least 9')
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    fit = op.socket_fit_audit()
    if fit['minimum_radial_clearance_mm'] < 0.30:
        raise AssertionError('snap-fit radial clearance fell below 0.30 mm')
    if fit['seated_minimum_radial_clearance_mm'] < 0.30:
        raise AssertionError('seated snap assembly radial clearance fell below 0.30 mm')
    if fit['seated_barb_groove_axial_overlap_mm'] < 0.50:
        raise AssertionError('snap barb does not have positive axial engagement inside the socket groove')
    if fit['pullout_shift_to_first_contact_mm'] is None or fit['pullout_shift_to_first_contact_mm'] <= 0.0:
        raise AssertionError('snap barb has no positive pullout retention contact')
    if fit['pin_minimum_wall_mm'] < 1.50:
        raise AssertionError('hollow snap-pin wall fell below 1.50 mm')

    half = op.build_oloid_half(radius_mm, t_count, v_count)
    full = op.build_parametric_oloid_surface(radius_mm, t_count, v_count)
    pin = op.build_snap_pin()
    pin_plate = op.build_snap_pin_plate(count=3)
    cradle = op.build_display_cradle(radius_mm)

    artifacts = []
    half_header = 'OloidRollerLab printable z-positive half; print two copies'
    # The two half files are intentionally byte-identical.  The shape and the
    # socket pattern share the mirror symmetry needed when one copy is turned
    # over for assembly, so no separate mirrored CAD model is required.
    artifacts.append(write_part(output_dir, 'oloid_half_a.stl', half_header, half))
    artifacts.append(write_part(output_dir, 'oloid_half_b.stl', half_header, half))
    artifacts.append(write_part(output_dir, 'oloid_full_reference.stl', 'OloidRollerLab closed reference surface; geometry audit model', full))
    artifacts.append(write_part(output_dir, 'snap_pin.stl', 'OloidRollerLab one hollow annular snap pin', pin))
    artifacts.append(write_part(output_dir, 'snap_pins_x3.stl', 'OloidRollerLab three hollow annular snap pins', pin_plate))
    artifacts.append(write_part(output_dir, 'display_cradle.stl', 'OloidRollerLab tabletop display cradle', cradle))

    half_hashes = [artifact['sha256'] for artifact in artifacts[:2]]
    metadata = {
        'schema': 'OloidRollerLab dimensions/v1',
        'deterministic': True,
        'units': 'mm',
        'parameters': {
            'radius_mm': radius_mm,
            't_samples': t_count,
            'v_samples': v_count,
            'socket_segments': op.SOCKET_SEGMENTS,
            'pin_segments': op.PIN_SEGMENTS,
        },
        'exact_geometry': {
            'surface_area_mm2': om.surface_area_closed_form(radius_mm),
            'surface_area_formula': '4*pi*r^2',
            'volume_mm3': om.volume_closed_form(radius_mm),
            'volume_coefficient': om.VOLUME_COEFFICIENT,
            'ruling_length_mm': om.RULING_COEFFICIENT * radius_mm,
            'ruling_formula': 'sqrt(3)*r',
            'gaussian_curvature': '0 (developable ruled surface)',
        },
        'snap_fit': fit,
        'half_files_byte_identical': half_hashes[0] == half_hashes[1],
        'socket_centers_mm': half['socket_centers_mm'],
        'cap_area_mm2': half['cap_area_mm2'],
        'artifacts': artifacts,
        'assembly_note': 'Print oloid_half_a/b (they are identical geometry), print three snap pins, and use the cradle only for display. No physical print result is claimed by this metadata.',
    }
    metadata_path = CAD_DIR / 'dimensions.json'
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
    return metadata


def main(argv=None):
    parser = argparse.ArgumentParser(description='Generate OloidRollerLab binary STL files with the Python standard library only.')
    parser.add_argument('--radius-mm', type=float, default=op.DEFAULT_RADIUS_MM, help='generating circle radius in millimetres (default 28)')
    parser.add_argument('--t-samples', type=int, default=op.DEFAULT_T_SAMPLES, help='odd ruling-direction sample count (default 193)')
    parser.add_argument('--v-samples', type=int, default=op.DEFAULT_V_SAMPLES, help='samples along each ruling (default 33)')
    parser.add_argument('--output-dir', type=Path, default=DEFAULT_OUTPUT_DIR, help='STL output directory (default project stl/)')
    args = parser.parse_args(argv)
    metadata = generate(args.radius_mm, args.t_samples, args.v_samples, args.output_dir)
    print('OloidRollerLab STL generation complete')
    print('radius_mm %.6f' % args.radius_mm)
    print('half_files_byte_identical %s' % metadata['half_files_byte_identical'])
    for artifact in metadata['artifacts']:
        print('%s triangles=%d bytes=%d volume_mm3=%.6f sha256=%s' % (
            artifact['filename'],
            artifact['triangles'],
            artifact['bytes'],
            artifact['signed_volume_mm3'],
            artifact['sha256'],
        ))
    print('dimensions_json %s' % (CAD_DIR / 'dimensions.json'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
