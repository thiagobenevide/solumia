from esteira import scene3d_packs, scene3d_sources

COLLECTIONS = {"mdi": {"license": "Apache-2.0"}, "simple-icons": {"license": "CC0-1.0"},
               "noncommercial": {"license": "CC-BY-NC-4.0"}}


def test_icons_keep_open_licenses_and_prefer_brand_sets():
    names = ["noncommercial:python", "mdi:language-python", "simple-icons:python"]
    assert scene3d_sources.pick_icon(names, COLLECTIONS) == "simple-icons:python"
    assert scene3d_sources.pick_icon(["noncommercial:x"], COLLECTIONS) is None


def test_smithsonian_row_needs_cc0_and_a_plain_glb():
    resource = {"url": "https://3d-api.si.edu/content/document/3d_package:ab-12/resources/x.glb",
                "category": "Low Resolution"}
    draco = {"url": "https://3d-api.si.edu/content/document/3d_package:ab-12/x_draco.glb",
             "category": "Low Resolution"}
    row = {"title": "Chandra X-ray Observatory", "content": {
        "descriptiveNonRepeating": {
            "metadata_usage": {"access": "CC0"}, "data_source": "National Air and Space Museum",
            "online_media": {"media": [{"type": "3d_voyager", "resources": [draco, resource]}]}},
        "freetext": {"notes": [{"content": "A telescope for X-rays."}]}}}
    url, text = scene3d_sources.si_glb(row)
    assert url == resource["url"] and "Chandra" in text and "telescope" in text
    row["content"]["descriptiveNonRepeating"]["metadata_usage"]["access"] = "Usage conditions"
    assert scene3d_sources.si_glb(row) is None


def test_space_photo_by_words():
    assert scene3d_sources.space_match("deep space, the pillars of creation") is not None
    assert scene3d_sources.space_match("orion nebula")[1] == "heic0601a"
    assert scene3d_sources.space_match("an office") is None


def test_credit_from_the_esa_page():
    page = ('<strong>Credit:</strong><div class="credit"><p>NASA, ESA and\n'
            ' <a>J. Hester</a></p></div>')
    assert scene3d_sources.credit_of(page) == "NASA, ESA and J. Hester"


def test_niches_only_name_known_packs():
    for names in scene3d_packs.NICHES.values():
        for name in names:
            assert name in scene3d_packs.PACKS
