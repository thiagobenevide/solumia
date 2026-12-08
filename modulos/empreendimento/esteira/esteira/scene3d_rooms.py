"""Interior sets for 3D scenes (plain data + resolution, no Blender): which room, its finishes
and its furniture. The runner builds them with scene3d_interiors.py.

A room is a film set: floor at z 0, its center at the origin where the cast stands, the back wall
at +y (the cameras look in from -y). Furniture: (Poly Haven model slug, (x, y), turn degrees,
largest side in meters, slug of the furniture it stands on or "").
"""

ROOMS = {
    "office": {
        "size": (8.0, 6.0, 3.0), "floor": "diagonal_parquet", "wall": "white_plaster_02",
        "furniture": [
            ("metal_office_desk", (0.0, 1.4), 180, 1.6, ""),
            ("modern_arm_chair_01", (0.0, 2.2), 180, 0.85, ""),
            ("classic_laptop", (0.1, 1.35), 180, 0.35, "metal_office_desk"),
            ("desk_lamp_arm_01", (0.6, 1.5), 200, 0.5, "metal_office_desk"),
            ("steel_frame_shelves_01", (-3.2, 2.5), 0, 2.0, ""),
            ("potted_plant_02", (3.3, 2.4), 0, 1.3, ""),
        ],
    },
    "dealership": {
        "size": (16.0, 12.0, 5.0), "floor": "marble_tiles", "wall": "white_plaster_02",
        "furniture": [
            ("metal_office_desk", (-4.5, 3.5), 180, 1.6, ""),
            ("modern_arm_chair_01", (-4.5, 4.3), 180, 0.85, ""),
            ("modern_arm_chair_01", (-4.8, 2.4), 10, 0.85, ""),
            ("classic_laptop", (-4.4, 3.45), 180, 0.35, "metal_office_desk"),
            ("potted_plant_01", (7.0, 5.0), 0, 1.6, ""),
            ("potted_plant_02", (-7.0, 5.0), 0, 1.6, ""),
            ("modern_coffee_table_01", (5.0, 3.0), 0, 1.0, ""),
        ],
    },
    "living_room": {
        "size": (7.0, 6.0, 2.8), "floor": "diagonal_parquet", "wall": "painted_plaster_wall",
        "furniture": [
            ("sofa_02", (0.0, 2.2), 180, 2.2, ""),
            ("modern_coffee_table_01", (0.0, 1.1), 0, 1.1, ""),
            ("ArmChair_01", (2.3, 1.0), 240, 0.9, ""),
            ("potted_plant_01", (-3.0, 2.4), 0, 1.3, ""),
            ("Shelf_01", (3.0, 2.7), 180, 1.6, ""),
        ],
    },
    "bank": {
        "size": (12.0, 9.0, 4.0), "floor": "marble_tiles", "wall": "white_plaster_02",
        "furniture": [
            ("metal_office_desk", (0.0, 1.6), 180, 1.6, ""),
            ("modern_arm_chair_01", (0.0, 2.4), 180, 0.85, ""),
            ("WoodenChair_01", (-0.5, 0.7), 20, 0.9, ""),
            ("classic_laptop", (0.0, 1.55), 180, 0.35, "metal_office_desk"),
            ("potted_plant_02", (5.0, 3.8), 0, 1.4, ""),
            ("wooden_bookshelf_worn", (-5.0, 4.0), 0, 2.0, ""),
        ],
    },
}
WORDS = {  # words of the room's "text" → room
    "dealership": ("dealership", "concession", "showroom", "car store", "car shop"),
    "living_room": ("living", "home", "house", "sala", "casa", "apartment", "lounge"),
    "bank": ("bank", "banco", "agency", "agência", "loan", "financ"),
    "office": ("office", "escritório", "work", "broker", "corretora", "desk"),
}


def room_kind(text):
    lowered = text.lower()
    for kind, words in WORDS.items():
        for word in words:
            if word in lowered:
                return kind
    return "office"


def plan(text, fetch_model, texture_maps):
    """Runner data of a room: size, finishes' maps, furniture with local model files."""
    kind = room_kind(text)
    room = ROOMS[kind]
    furniture = []
    for slug, (x, y), turn, size, on in room["furniture"]:
        try:
            file = str(fetch_model(slug))
        except OSError as error:
            print(f"  ! furniture {slug}: {error}")
            continue
        furniture.append({"slug": slug, "file": file, "at": [x, y], "turn": turn,
                          "size": size, "on": on})
    finishes = {}
    for role in ("floor", "wall"):
        try:
            finishes[role] = texture_maps(room[role])
        except OSError as error:
            print(f"  ! room {role}: {error}")
            finishes[role] = {}
    return {"kind": kind, "size": list(room["size"]), "maps": finishes, "furniture": furniture}
