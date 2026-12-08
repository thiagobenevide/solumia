"""Electronics prefabs for educational scenes (runs inside Blender), built from geometry because
there are no open models of them. Proportions from the device literature (docs/research, problem
technical-visualization):
- wafer: 300 mm silicon disc, 775 µm thick, a grid of dies; the processed surface shows thin-film
  interference colors (Principled "Thin Film"), the look of a real patterned wafer;
- die: one chip of the wafer: cores, cache (regular SRAM arrays) and I/O ring;
- chip: packaged part, `text` picks it: "cpu" (substrate + nickel heat spreader), "gpu" (bare die
  on a large substrate ringed by capacitors) or "ram" (DIMM: green PCB, 8 DRAM packages, gold
  fingers);
- transistor: FinFET cross-section (Hisamoto et al. 2000): substrate, fins, shallow-trench oxide,
  gate dielectric and the metal gate wrapping the fin on three sides, source/drain epitaxy.
Every prefab is about 1 unit across: the scene's "scale" sets its size.
"""
import math

from scene3d_prefabs import empty, make_material, part  # Blender runs these as top-level modules

ELECTRONIC = ("wafer", "die", "chip", "transistor")
LOOKS = {
    "silicon": {"color": [0.55, 0.57, 0.62], "metallic": 1.0, "roughness": 0.12, "emission": 0.0,
                "alpha": 1.0},
    "substrate": {"color": [0.02, 0.1, 0.045], "metallic": 0.0, "roughness": 0.22,
                  "emission": 0.0, "alpha": 1.0},
    "nickel": {"color": [0.78, 0.78, 0.76], "metallic": 1.0, "roughness": 0.38, "emission": 0.0,
               "alpha": 1.0},
    "gold": {"color": [1.0, 0.76, 0.33], "metallic": 1.0, "roughness": 0.18, "emission": 0.0,
             "alpha": 1.0},
    "mold": {"color": [0.03, 0.03, 0.035], "metallic": 0.0, "roughness": 0.55, "emission": 0.0,
             "alpha": 1.0},
    "ceramic": {"color": [0.55, 0.45, 0.3], "metallic": 0.0, "roughness": 0.4, "emission": 0.0,
                "alpha": 1.0},
    "oxide": {"color": [0.6, 0.8, 0.95], "metallic": 0.0, "roughness": 0.1, "emission": 0.0,
              "alpha": 0.35},
    "gate": {"color": [0.72, 0.45, 0.2], "metallic": 1.0, "roughness": 0.3, "emission": 0.0,
             "alpha": 1.0},
    "dielectric": {"color": [0.9, 0.85, 0.2], "metallic": 0.0, "roughness": 0.3, "emission": 0.0,
                   "alpha": 1.0},
    "source": {"color": [0.85, 0.25, 0.2], "metallic": 0.2, "roughness": 0.4, "emission": 0.0,
               "alpha": 1.0},
    "drain": {"color": [0.2, 0.4, 0.85], "metallic": 0.2, "roughness": 0.4, "emission": 0.0,
              "alpha": 1.0},
    "bulk": {"color": [0.3, 0.33, 0.4], "metallic": 0.6, "roughness": 0.35, "emission": 0.0,
             "alpha": 1.0},
}
WAFER_DIES = 15  # dies across a 300 mm wafer (~20 mm dies)
THIN_FILM = 420.0  # nm: oxide/nitride stack thickness that gives the wafer its colors
# interference colors of a thin oxide on silicon as thickness/view angle grow (Newton's series)
INTERFERENCE = ((0.0, (0.55, 0.35, 0.75)), (0.25, (0.25, 0.4, 0.9)), (0.45, (0.3, 0.75, 0.8)),
                (0.65, (0.45, 0.8, 0.35)), (0.85, (0.9, 0.75, 0.3)), (1.0, (0.85, 0.4, 0.6)))


def look(owner, name):
    material = make_material(owner + "_" + name, LOOKS[name])
    if LOOKS[name]["alpha"] < 1 and hasattr(material, "surface_render_method"):
        material.surface_render_method = "BLENDED"
    return material


def patterned(owner, cells, film=True):
    """Processed silicon: a grid of dies/blocks (brick texture) with thin-film interference."""
    material = look(owner, "silicon")
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes["Principled BSDF"]
    coordinates = nodes.new("ShaderNodeTexCoord")
    if film and "Thin Film Thickness" in shader.inputs:
        shader.inputs["Thin Film IOR"].default_value = 2.0
        tint = thin_film(nodes, links, coordinates, shader)
    else:
        tint = None
    grid = nodes.new("ShaderNodeTexBrick")
    grid.offset = 0.0
    grid.inputs["Scale"].default_value = cells
    grid.inputs["Mortar Size"].default_value = 0.06  # scribe lanes between dies
    grid.inputs["Brick Width"].default_value = 1.0
    grid.inputs["Row Height"].default_value = 1.0
    grid.inputs["Color1"].default_value = (0.55, 0.57, 0.65, 1)
    grid.inputs["Color2"].default_value = (0.5, 0.52, 0.6, 1)
    grid.inputs["Mortar"].default_value = (0.12, 0.12, 0.13, 1)
    links.new(coordinates.outputs["Object"], grid.inputs["Vector"])
    if tint:  # dies take the film color, scribe lanes stay grey
        colored = nodes.new("ShaderNodeMix")
        colored.data_type = "RGBA"
        colored.blend_type = "MULTIPLY"
        colored.inputs["Factor"].default_value = 0.85
        links.new(grid.outputs["Color"], colored.inputs["A"])
        links.new(tint.outputs["Color"], colored.inputs["B"])
        links.new(colored.outputs["Result"], shader.inputs["Base Color"])
    else:
        links.new(grid.outputs["Color"], shader.inputs["Base Color"])
    rough = nodes.new("ShaderNodeMapRange")
    rough.inputs["To Min"].default_value = 0.55  # Fac 0 = lane: matte
    rough.inputs["To Max"].default_value = 0.06  # Fac 1 = die: polished
    links.new(grid.outputs["Fac"], rough.inputs["Value"])
    links.new(rough.outputs["Result"], shader.inputs["Roughness"])
    return material


def thin_film(nodes, links, coordinates, shader):
    """Film thickness drifts across the surface (deposition is never uniform): the interference
    color changes from die to die, the rainbow of a real patterned wafer."""
    drift = nodes.new("ShaderNodeTexNoise")
    drift.inputs["Scale"].default_value = 1.6
    drift.inputs["Detail"].default_value = 1.0
    links.new(coordinates.outputs["Object"], drift.inputs["Vector"])
    thickness = nodes.new("ShaderNodeMapRange")
    thickness.inputs["To Min"].default_value = THIN_FILM * 0.6
    thickness.inputs["To Max"].default_value = THIN_FILM * 1.5
    links.new(drift.outputs["Fac"], thickness.inputs["Value"])
    links.new(thickness.outputs["Result"], shader.inputs["Thin Film Thickness"])
    return interference_tint(nodes, links, drift)


def interference_tint(nodes, links, drift):
    """Film colors for renderers without thin film (EEVEE): optical path = thickness drift plus
    the view angle (a grazing view sees a longer path through the film)."""
    angle = nodes.new("ShaderNodeLayerWeight")
    angle.inputs["Blend"].default_value = 0.4
    path = nodes.new("ShaderNodeMath")
    path.operation = "MULTIPLY_ADD"
    path.inputs[1].default_value = 0.8
    links.new(drift.outputs["Fac"], path.inputs[0])
    links.new(angle.outputs["Facing"], path.inputs[2])
    wrap = nodes.new("ShaderNodeMath")
    wrap.operation = "FRACT"
    links.new(path.outputs["Value"], wrap.inputs[0])
    ramp = nodes.new("ShaderNodeValToRGB")
    elements = ramp.color_ramp.elements
    elements[0].position, elements[0].color = INTERFERENCE[0][0], (*INTERFERENCE[0][1], 1)
    elements[1].position, elements[1].color = INTERFERENCE[-1][0], (*INTERFERENCE[-1][1], 1)
    for position, color in INTERFERENCE[1:-1]:
        element = elements.new(position)
        element.color = (*color, 1)
    links.new(wrap.outputs["Value"], ramp.inputs["Fac"])
    return ramp


def add_wafer(thing):
    root = empty(thing["id"])
    owner = thing["id"]
    disc = part(owner + "_disc", "cylinder", root, (0, 0, 0), (0.5, 0.5, 0.0026),
                patterned(owner, WAFER_DIES))
    disc.data.polygons.foreach_set("use_smooth", [True] * len(disc.data.polygons))
    notch = part(owner + "_notch", "cylinder", root, (0, -0.5, 0), (0.006, 0.006, 0.004),
                 look(owner, "mold"))
    notch.hide_render = True  # orientation notch: kept as a marker, not drawn
    return root


def add_die(thing):
    """Die seen from above: 4 cores, a cache block, the I/O ring (≈ 1 x 0.8)."""
    root = empty(thing["id"])
    owner = thing["id"]
    part(owner + "_base", "cube", root, (0, 0, 0), (0.5, 0.4, 0.02), patterned(owner, 40, True))
    core = patterned(owner + "_core", 18)
    for column in range(2):
        for row in range(2):
            location = (-0.3 + column * 0.24, -0.15 + row * 0.3, 0.022)
            part(f"{owner}_core_{column}{row}", "cube", root, location, (0.1, 0.12, 0.004), core)
    cache = patterned(owner + "_cache", 70)
    part(owner + "_cache", "cube", root, (0.25, 0, 0.022), (0.18, 0.3, 0.004), cache)
    ring = look(owner, "gold")
    for side in (-1, 1):
        part(f"{owner}_io_x{side}", "cube", root, (0, side * 0.385, 0.021), (0.48, 0.008, 0.003),
             ring)
        part(f"{owner}_io_y{side}", "cube", root, (side * 0.485, 0, 0.021), (0.008, 0.38, 0.003),
             ring)
    return root


def add_cpu(root, owner):
    part(owner + "_substrate", "cube", root, (0, 0, 0), (0.5, 0.5, 0.025), look(owner, "substrate"),
         True)
    part(owner + "_lid", "cube", root, (0, 0, 0.06), (0.36, 0.4, 0.035), look(owner, "nickel"),
         True)
    pads = look(owner, "gold")
    for index in range(12):
        x = -0.44 + index * 0.08
        part(f"{owner}_pad_{index}", "cube", root, (x, -0.46, 0.026), (0.025, 0.015, 0.002), pads)


def add_gpu(root, owner):
    part(owner + "_substrate", "cube", root, (0, 0, 0), (0.5, 0.5, 0.025), look(owner, "substrate"),
         True)
    part(owner + "_die", "cube", root, (0, 0, 0.035), (0.22, 0.18, 0.012), patterned(owner, 30))
    caps = look(owner, "ceramic")
    for index in range(16):
        angle = 2 * math.pi * index / 16
        location = (0.34 * math.cos(angle), 0.3 * math.sin(angle), 0.035)
        part(f"{owner}_cap_{index}", "cube", root, location, (0.02, 0.012, 0.01), caps)


def add_ram(root, owner):
    part(owner + "_pcb", "cube", root, (0, 0, 0), (0.5, 0.008, 0.12), look(owner, "substrate"))
    mold = look(owner, "mold")
    for index in range(8):
        x = -0.42 + index * 0.12
        part(f"{owner}_dram_{index}", "cube", root, (x, -0.016, 0.02), (0.045, 0.008, 0.06), mold,
             True)
    gold = look(owner, "gold")
    for index in range(40):
        x = -0.47 + index * 0.024
        part(f"{owner}_pin_{index}", "cube", root, (x, -0.009, -0.105), (0.008, 0.002, 0.014),
             gold)


def add_chip(thing):
    root = empty(thing["id"])
    variant = (thing.get("text") or "cpu").strip().lower()
    builders = {"cpu": add_cpu, "gpu": add_gpu, "ram": add_ram}
    builders.get(variant, add_cpu)(root, thing["id"])
    return root


def add_transistor(thing):
    """FinFET cross-section, three fins under one gate (≈ 1 wide)."""
    root = empty(thing["id"])
    owner = thing["id"]
    part(owner + "_bulk", "cube", root, (0, 0, -0.2), (0.5, 0.3, 0.12), look(owner, "bulk"))
    part(owner + "_sti", "cube", root, (0, 0, -0.05), (0.5, 0.3, 0.03), look(owner, "oxide"))
    fin = look(owner, "bulk")
    for index in range(3):
        x = -0.25 + index * 0.25
        part(f"{owner}_fin_{index}", "cube", root, (x, 0, 0.02), (0.03, 0.3, 0.12), fin)
        part(f"{owner}_source_{index}", "cube", root, (x, -0.22, 0.06), (0.06, 0.07, 0.1),
             look(owner, "source"), True)
        part(f"{owner}_drain_{index}", "cube", root, (x, 0.22, 0.06), (0.06, 0.07, 0.1),
             look(owner, "drain"), True)
    part(owner + "_dielectric", "cube", root, (0, 0, 0.06), (0.4, 0.075, 0.13),
         look(owner, "dielectric"))
    part(owner + "_gate", "cube", root, (0, 0, 0.12), (0.42, 0.07, 0.16), look(owner, "gate"))
    return root


BUILDERS = {"wafer": add_wafer, "die": add_die, "chip": add_chip, "transistor": add_transistor}


def add_electronic(thing):
    return BUILDERS[thing["kind"]](thing)
