# Rumpo

Rumpo is the app's own character. He is modelled, rendered and animated from
the code in this folder, so there is no outside artwork to license.

- `kit.py`: materials, fur, lights and camera
- `rumpo.py`: Rumpo and the iPhone's poses, one per game
- `tvposes.py`: the poses that only the TV's games need
- `layers.py`: renders one pose as separate see-through pieces (body, eyes,
  lids, hat, each arm with what it holds) and notes where they join
- `scene.py`: renders the party room, balloons and paper
- `motion.py`: how every pose moves, and the export for both apps
- `web.py`: the browser controller's copies, small looping pictures drawn from
  the same sheets and movements (run it after `motion.py`)

You need Python with Blender's `bpy` library and Pillow:

    python layers.py headsUp renders 720 30
    python layers.py hero renders 1000 32
    python scene.py renders/scene 40
    python motion.py renders renders/scene

The numbers are the width in pixels and the render samples. The last line
writes `ios/Shared/Rumpo`: one sheet of pieces per pose in `Rumpo.xcassets`,
and every movement in `rumpo-rigs.json`. It needs the layers of every pose,
because it writes the whole file each time. To change only a movement, edit
`motion.py` and run that line again.

To add a game, write its pose in `rumpo.py` or `tvposes.py`, its movement in
`motion.py`, and its name in `RumpoArt` in `ios/Shared/Rumpo/RumpoView.swift`.
