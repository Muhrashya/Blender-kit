# Acting (people and characters who do something)

Contents: 1 before keying | 2 timing | 3 common actions | 4 mood in the body | 5 two characters

## 1. Before keying
Write one line: "She hears a noise, stops, turns her head, then her body." Every comma is a pose. Eyes move first, then head, then shoulders, then hips, then feet.

## 2. Timing [START] (24 fps)
| Part | Frames |
|---|---|
| Look at something (eyes, then head) | 2, then 6-10 |
| Reaction pause before an action | 8-16 |
| Reach for a cup | 14-20, hand slows down before contact |
| Hold a pose so that it reads | at least 8, a joke or a shock 16-24 |
| Small settle after stopping | 6-10 |
| Blink | 2 down, 1 closed, 3 up; often on a head turn |

## 3. Common actions (key poses for `motion_type="poses"`)
Example, she takes a cup and drinks: `poses=[{"frame": 1}, {"frame": 10, "look_at": "SM_Cup"}, {"frame": 28, "hand_R": "SM_Cup", "lean": 14, "hold": 6}, {"frame": 52, "hand_R": [-0.05, -0.18, 1.5], "look_at": [0, -5, 1.5], "lean": -3, "hold": 14}]` with `"take_R": "SM_Cup"` in the pose where the hand arrives and `"drop_R": true` where it lets go: the cup moves with the hand in between and stays where it was put.
| Action | Poses |
|---|---|
| Sit down (`motion_type="sit"`, own seat: `"sit": 0.45`) | look back, bend forward, hips go back and down, hands to the seat, weight lands, back settles |
| Stand up | feet back, upper body forward over the feet, push, straighten, small step |
| Pick up | look, step close, knees bend, hand opens before it arrives, grip, weight pulls the shoulder down, lift with the legs |
| Open a door | hand to the handle, push down, shoulder leads, step through, hand lets go last |
| Wave (`motion_type="wave"` or `"hand_R": "wave"`) | elbow up, hand follows late, 2-3 small arcs, body leans a little |
| Point | eyes first, small move back, arm snaps out, holds 12 frames |
| Turn around | eyes, head, shoulders, hips, foot, other foot: `{"frame": 12, "look_at": "SM_Door"}`, then `{"frame": 34, "turn": 160, "look_at": "SM_Door", "hold": 8}`; over 30 degrees the feet step round by themselves (plus = to its right) |
| Look at something | `"look_at"` turns the head, and the chest for things at the side; for something behind it the answer names the `turn` that is needed |
| Fall | loses balance first (arms), hips drop, hand or shoulder hits, bounce of 2-4 frames, still |
| Type, read, wait | tiny breathing, one weight shift every 2-3 seconds, one bigger move per shot |

## 4. Mood in the body
| Mood | Spine and head | Tempo |
|---|---|---|
| Sad, tired | bent forward, head low, arms hang | slow, long holds |
| Proud, sure | chest up, chin level, wide feet | few, clean moves |
| Afraid | shoulders up, weight back, elbows close | freeze, then quick small moves |
| Angry | chest forward, fists, head low | sudden, short pauses |
| Happy | light on the feet, open arms | quick, bouncy, overlapping |

## 5. Two characters
Only one acts at a time; the other listens (blink, small nod, eyes follow). Leave 6-12 frames between one's action and the other's answer. Eyes meet at the same height line; check it through the camera.
