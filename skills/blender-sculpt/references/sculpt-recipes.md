# Sculpt recipes (stroke lists for mesh_sculpt)

Contents: 1 how to write strokes | 2 recipes per object | 3 strength and radius guide | 4 theme notes

## 1. How to write strokes
- Points are world space. Each point snaps to the nearest surface point, so take them from the bounding box: `get_object_info` gives location and dimensions; the top centre is (cx, cy, cz + h/2).
- A stroke is a polyline: 2 points for a straight line, 3-6 for a curve. The tool resamples it every 20% of the radius, and each vertex takes the strongest weight along the whole line (no double strength where samples overlap).
- `radius` is metres. Default: 10% of the object's largest side. `strength` 0-1 scales the move: draw, inflate and crease move at most radius x 0.5 x strength.
- `symmetry_x=true` mirrors every stroke across the object's local X = 0 (put the origin on the centre line).
- One op per call. Check with `look` after each pass, not after each stroke.

## 2. Recipes per object
| Object | Passes (op: where, radius as % of size, strength) |
|---|---|
| Rock, boulder | remesh size/64 -> noise: whole mesh, 30%, 0.8, seed per rock -> flatten: top and one side, 35%, 0.8 -> crease: 1-2 cracks, 8%, 0.6 -> smooth: 1 pass, 0.3 |
| Cliff face | remesh -> flatten: front, 40% -> crease: 3-5 horizontal strata, 6% -> noise: 15%, 0.5 |
| Tree trunk, bark | subdivide 2 -> crease: vertical lines around the trunk, 4%, 0.5 -> noise: 8%, 0.4 |
| Creature head (symmetric) | remesh size/80 -> grab: jaw forward, brow up, 25% -> clay: cheeks, brow ridge, 12% -> crease: mouth line, eye sockets, 6% -> pinch: brow edge, 6% -> smooth: 3 iterations |
| Stylized face (cartoon, anime) | subdivide 2 -> grab: cheeks out, chin down, 25% -> flatten: forehead and cheek planes, 20% -> crease: mouth corners, 4%, 0.4 -> smooth: 4 iterations |
| Body, muscles | remesh size/96 -> clay: muscle masses along their direction, 10% -> crease: separations, 5% -> smooth: 2 iterations |
| Cloth fold | subdivide 2 -> crease: fold valleys, 5% -> pinch: fold ridges, 5% -> draw: fold tops, 6%, 0.4 |
| Food (bread, mushroom cap) | remesh -> inflate: whole mesh, 0.3 -> crease: scoring lines, 4% -> noise: 10%, 0.3 |
| Soft, melted shape | remesh -> grab: down along -Z at the bottom edge, 30% -> inflate: lower half, 20% -> smooth: 5 iterations |
| Vehicle panel dents (realistic) | subdivide 1 -> deflate: dent centre, 8%, 0.3 -> smooth: 2 iterations |

## 3. Strength and radius guide
| Pass | Radius (% of size) | Strength | Ops |
|---|---|---|---|
| Big forms | 15-30 | 0.4-0.8 | grab, draw, clay, inflate, flatten |
| Medium forms | 5-12 | 0.3-0.6 | crease, pinch, clay, smooth |
| Small detail | 1-4 | 0.2-0.4 | noise, short crease strokes |
Mesh density: an edge should be under half the smallest radius you will use. The tool warns when it is not.

## 4. Theme notes
| Theme | Sculpt |
|---|---|
| realistic | all three passes; bake to normal maps after retopo |
| stylized | big and medium passes; small detail only as painted texture |
| cartoon, anime, comic | big forms and crisp planes; no noise; keep silhouettes simple |
| lowpoly, voxel, pixel | no sculpting: shape with `mesh_modifier` recipes `lowpoly_facets` or `voxelize` |
