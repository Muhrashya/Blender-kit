# Verdict template

Contents: 1 verdict block | 2 defect severity

## 1. Verdict block (write to <session_dir>/assets/<asset>/qa.md)
```
ASSET: <name>   TYPE: <type>   TARGET: <target_mode>   GOES TO: <render | file for profile (status SEED|VERIFIED)>
DATE: <YYYY-MM-DD>   BLENDER: <version>
AUDITS: audit_mesh pass=<bool> tris=<n>/<budget> | audit_topology ngons=<n> joint_poles=<n> | audit_uv density=<n> | audit_rig pass=<bool> | audit_anim pass=<bool> | audit_flipbook pass=<bool>
FILM / SCENE: <scene audit pass=<bool> | shots passed <n>/<n> | seconds <planned>/<real> | render jobs done <n>/<n> | warnings>
SEEN: <one line per point of step 4>
SCREENS: <files>
DEFECTS: <table: id | severity | description | evidence | route>
OPEN ASSUMPTIONS: <list or none>
VERDICT: SHIP | NO-SHIP
```
## 2. Defect severity
| Severity | Examples | Effect on verdict |
|---|---|---|
| Blocker | any audit fail, real-time file over budget, STALE stage, ngon on a bending part, pole at a joint, missing deliverable, black or frozen frames, camera inside an object | NO-SHIP |
| Major | does not look like the reference or the brief, visible bake artifact, floating or sinking objects, subject hard to see, two shots that do not cut together, naming errors, texel density off | NO-SHIP |
| Minor | small shading nit, optional detail missing, cosmetic naming | SHIP with the list |
