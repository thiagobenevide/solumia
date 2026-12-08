"""Realistic people for 3D scenes, generated locally with MPFB (MakeHuman for Blender; GPL code,
CC0 assets). Papers (docs/research, problem digital-humans): MakeHuman's parametric body (macro
targets: gender, age, weight, muscle, height, ethnicity) on a standard skeleton; SMPL-style linear
blend skinning; text-to-motion (MDM) is a later step.

Two halves:
- outside Blender: `spec(text)` reads a short description ("young african woman, elegant suit")
  into body parameters with keyword rules (no LLM), `ensure(text)` builds and caches
  assets3d/people/<slug>.blend;
- inside Blender (`main`, run as a script with MPFB installed): builds the person and saves it.
"""
import json
import sys
from pathlib import Path

FOLDER_NAME = "people"
RIG = "game_engine"  # Unreal-style bone names: upperarm_l, lowerarm_l, thigh_l, calf_l, neck_01
GENDER = {"female": 0.0, "male": 1.0}
AGE = {"young": 0.5, "middleage": 0.75, "old": 0.95}  # MakeHuman: 0.5 = 25 years, 1.0 = 90
WORDS = {
    "gender": {"female": ("woman", "female", "girl", "mulher", "moça", "senhora", "lady"),
               "male": ("man", "male", "boy", "homem", "rapaz", "senhor", "guy")},
    "age": {"young": ("young", "jovem", "student"), "old": ("old", "elderly", "idoso", "idosa",
                                                           "senior", "aposentad"),
            "middleage": ("middle", "adult", "adulto", "adulta", "meia-idade")},
    "race": {"african": ("african", "black", "negro", "negra", "preto", "preta"),
             "asian": ("asian", "asiático", "asiática", "japanese", "chinese"),
             "caucasian": ("caucasian", "white", "branco", "branca")},
    "outfit": {"elegant": ("suit", "elegant", "business", "terno", "executiv", "formal"),
               "work": ("work", "worker", "operário", "mechanic", "engineer"),
               "sport": ("sport", "gym", "runner", "atleta", "esport")},
    "build": {"heavy": ("fat", "heavy", "gordo", "gorda", "chubby"),
              "slim": ("thin", "slim", "magro", "magra"),
              "strong": ("strong", "muscular", "forte")},
}
OUTFITS = {  # (male, female) MakeHuman system clothes
    "casual": ("male_casualsuit01", "female_casualsuit01"),
    "elegant": ("male_elegantsuit01", "female_elegantsuit01"),
    "work": ("male_worksuit01", "female_casualsuit02"),
    "sport": ("male_casualsuit06", "female_sportsuit01"),
}
HAIR = {"male": "short02", "female": "long01"}
SHOES = {"male": "shoes02", "female": "shoes05"}
BUILD = {"average": (0.5, 0.5), "heavy": (0.9, 0.5), "slim": (0.2, 0.4), "strong": (0.55, 0.9)}


def pick(text, group, default):
    lowered = text.lower()
    for value, words in WORDS[group].items():
        for word in words:
            if word in lowered:
                return value
    return default


def spec(text):
    """Body and outfit from a short description; defaults: young caucasian man, casual."""
    return {"gender": pick(text, "gender", "male"), "age": pick(text, "age", "young"),
            "race": pick(text, "race", "caucasian"), "outfit": pick(text, "outfit", "casual"),
            "build": pick(text, "build", "average")}


def slug(person):
    return "_".join((person["age"], person["race"], person["gender"], person["outfit"],
                     person["build"]))


def ensure(text):
    """Path of the person's .blend, built once (MPFB must be installed in Blender)."""
    from esteira import scene3d, scene3d_assets
    person = spec(text)
    output = scene3d_assets.FOLDER / FOLDER_NAME / f"{slug(person)}.blend"
    if output.exists():
        return output
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [str(scene3d.BLENDER), "-b", "-P", str(Path(__file__)), "--",
               json.dumps(person), str(output)]
    scene3d.run_blender_command(command, timeout=1800).check_returncode()
    return output


# ---------------------------------------------------------------- inside Blender

def mpfb_paths():
    from bl_ext.user_default.mpfb.services.locationservice import LocationService
    return Path(LocationService.get_user_data())


def asset(data, kind, name, extension):
    return str(data / kind / name / f"{name}.{extension}")


def build_person(person):
    import bpy
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService
    data = mpfb_paths()
    macro = TargetService.get_default_macro_info_dict()
    weight, muscle = BUILD[person["build"]]
    macro.update(gender=GENDER[person["gender"]], age=AGE[person["age"]], weight=weight,
                 muscle=muscle)
    races = {"african": 0.0, "asian": 0.0, "caucasian": 0.0}
    races[person["race"]] = 1.0
    macro["race"] = races
    body = HumanService.create_human(macro_detail_dict=macro, scale=0.1)
    skin = f"{person['age']}_{person['race']}_{person['gender']}"
    HumanService.set_character_skin(asset(data, "skins", skin, "mhmat"), body)
    gender_index = 0 if person["gender"] == "male" else 1
    wear = [("eyes", "high-poly", "Eyes"), ("eyebrows", "eyebrow001", "Eyebrows"),
            ("eyelashes", "eyelashes01", "Eyelashes"),
            ("hair", HAIR[person["gender"]], "Hair"),
            ("clothes", OUTFITS[person["outfit"]][gender_index], "Clothes"),
            ("clothes", SHOES[person["gender"]], "Clothes")]
    HumanService.add_builtin_rig(body, RIG)
    for kind, name, asset_type in wear:
        HumanService.add_mhclo_asset(asset(data, kind, name, "mhclo"), body,
                                     asset_type=asset_type, subdiv_levels=0)
    rig = body.parent
    collection = bpy.data.collections.new("person")
    bpy.context.scene.collection.children.link(collection)
    for obj in [rig, *rig.children_recursive]:
        for owner in list(obj.users_collection):
            owner.objects.unlink(obj)
        collection.objects.link(obj)
    rig.name = "person_rig"
    return collection


def main():
    import bpy
    arguments = sys.argv[sys.argv.index("--") + 1:]
    person, output = json.loads(arguments[0]), arguments[1]
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    build_person(person)
    bpy.ops.file.pack_all()  # textures inside the .blend: the scene needs no MPFB paths
    bpy.ops.wm.save_as_mainfile(filepath=output)


if __name__ == "__main__":
    main()
