# Rumpo

Rumpo is the app's own character. He is modelled and rendered from the code in
this folder, so there is no outside artwork to license.

- `kit.py`: materials, fur, lights and camera
- `rumpo.py`: Rumpo and every pose, one per game
- `export_assets.py`: trims the renders and writes them to `Assets.xcassets/Rumpo`

To redraw a pose you need Python with Blender's `bpy` library and Pillow:

    python rumpo.py headsUp renders/headsUp.png 800 28
    python export_assets.py renders

The numbers are the width in pixels and the render samples. `hero` is the party
scene at the top of the home screen (1200 wide, 32 samples).

To add a game, write a pose for it in `rumpo.py`, then add its name to
`RumpoArt` in `ios/GameLabController/Views/PhonePlay/RumpoArt.swift`.
