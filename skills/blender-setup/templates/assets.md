# Asset index + log

One row per asset, scene or film. The router reads this to find the ACTIVE asset (Status = IN-PROGRESS or BLOCKED).
Per-asset detail lives in state.md in the session folder (`<session_dir>/assets/<asset>/`; with `session_storage: workspace` in blender-out/<asset>/). blender-qa writes the verdict. Never edit a verdict by hand.

| Asset | Mode | Role | Stage | Status (IN-PROGRESS / BLOCKED / SHIP / NO-SHIP) | Tris / Budget or seconds | Goes to (profile or render) | Date | State file |
|---|---|---|---|---|---|---|---|---|
