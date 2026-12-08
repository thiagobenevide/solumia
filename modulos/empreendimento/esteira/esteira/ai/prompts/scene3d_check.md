These images are stills of the shots of a rendered 3D animation titled "{titulo}", one per shot.

Each shot must clearly show its item:
{itens}

The style is deliberately simple: characters and objects are built from basic shapes (the astronaut is
a stylized figure of spheres, boxes and cylinders, with a gold visor). Judge items by what they stand
for in that style: a white stylized figure with a helmet IS an astronaut in a suit; small glowing
spheres ARE particles or a leak. Never ask for realism, new models, textures, particle systems,
outlines or extra scenery: only what camera, light, position, scale, color or text can fix.

Image k shows item k. For each numbered item, answer whether image k shows it clearly ("shown",
same order). List only concrete problems in "issues", each starting with its image number
("2: the astronaut is cut off at the bottom; use a wider framing"): object outside the frame, too
dark, text covering the subject, wrong scale, something unreadable. Fixes may only use framing
(wide, medium, close, detail), angle, camera move, captions or the named actions. An empty list is
the right answer when the images already communicate the items.

Respond in JSON: {{"shown": [true, false], "issues": ["..."]}}
