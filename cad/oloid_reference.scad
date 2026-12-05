// OloidRollerLab OpenSCAD reference model.
// The authoritative zero-dependency generator is generate_oloid.py; this file
// is a readable parametric reference for CAD inspection and experimentation.
// Units: millimetres.  OpenSCAD trigonometric functions use degrees.

r = 28;             // generating-circle radius
nt = 65;            // odd number of ruling samples for inspection
nv = 13;            // samples along each ruling
tmax = 120;         // degrees; equivalent to 2*pi/3 radians
socket_entry_r = 2.55;
socket_groove_r = 3.10;
socket_bottom_r = 2.45;
socket_depth = 4.8;
socket_relief_tip_depth = socket_depth + socket_bottom_r / 0.8;

function sign(sel) = sel == 0 ? 1 : -1;
function idx(sel, i, j) = sel * nt * nv + i * nv + j;
function point_A(td) = [r * sin(td), r * (-0.5 - cos(td)), 0];
function point_B(td, s) =
  let(c = cos(td), q = max(0, 1 + 2 * c))
  [0, r * (0.5 - c / (1 + c)), s * r * sqrt(q) / (1 + c)];
function surf(td, v, s) = (1 - v) * point_A(td) + v * point_B(td, s);

points = [
  for (sel = [0:1], i = [0:nt-1], j = [0:nv-1])
    surf(-tmax + 2 * tmax * i / (nt - 1), j / (nv - 1), sign(sel))
];

// Reference triangulation.  The Python generator performs exact position
// welding, endpoint-seam diagonal selection, manifold orientation, and binary
// STL validation; this OpenSCAD file is intentionally compact.
faces = concat(
  [for (sel = [0:1], i = [0:nt-2], j = [0:nv-2])
    [idx(sel,i,j), idx(sel,i+1,j), idx(sel,i+1,j+1)]],
  [for (sel = [0:1], i = [0:nt-2], j = [0:nv-2])
    [idx(sel,i,j), idx(sel,i+1,j+1), idx(sel,i,j+1)]]
);

module oloid_reference() {
  polyhedron(points=points, faces=faces, convexity=4);
}

module oloid_half_reference() {
  intersection() {
    oloid_reference();
    translate([-1.1*r, -1.6*r, 0]) cube([2.2*r, 3.2*r, 1.1*r]);
  }
}

module socket_cavity_reference() {
  // Idealized surface of revolution for the validated blind annular socket:
  // 1.1 mm entry throat, expansion to the retention groove at z=1.5 mm,
  // constant groove through z=2.8 mm, then a taper and conical blind relief.
  rotate_extrude($fn=64)
    polygon(points=[
      [0,0], [socket_entry_r,0], [socket_entry_r,1.1],
      [socket_groove_r,1.5], [socket_groove_r,2.8],
      [socket_bottom_r,3.5], [socket_bottom_r,socket_depth], [0,socket_relief_tip_depth]
    ]);
}

module socketed_half_reference() {
  difference() {
    oloid_half_reference();
    for (xy = [[-0.32*r, 0.18*r], [0.32*r, 0.18*r], [0, -0.62*r]])
      translate([xy[0], xy[1], -0.01])
        socket_cavity_reference();
  }
}

module snap_pin_reference() {
  // Simplified visual reference, not the validated hollow annular snap mesh.
  rotate_extrude($fn=64)
    polygon(points=[
      [2.10,0], [2.10,0.9], [2.20,1.2], [2.75,1.8], [2.75,2.4],
      [2.20,3.0], [2.20,3.3], [2.20,4.2], [2.20,5.1], [2.20,5.4],
      [2.75,6.0], [2.75,6.6], [2.20,7.2], [2.10,7.5], [2.10,8.4],
      [0.50,8.4], [0.50,0]
    ]);
}

module cradle_reference() {
  // Simple display-cradle silhouette.  The Python artifact uses a smooth
  // heightfield valley and raised end zones.
  difference() {
    cube([100.8, 58.8, 10], center=true);
    translate([0, 0, 6]) rotate([0, 90, 0]) cylinder(h=102, r=7, center=true, $fn=48);
  }
}

// Uncomment one module at a time for interactive inspection.
socketed_half_reference();
// snap_pin_reference();
// cradle_reference();
