import numpy as np
from esteira import scene3d_motion as motion
from esteira import scene3d_sound as sound


def walk_scene(ground):
    return {"ground": ground, "duration": 6.0,
            "actions": [{"kind": "walk", "start": 0.0, "end": 6.0, "strength": 1.0},
                        {"kind": "float", "start": 0.0, "end": 6.0}]}


def test_steps_land_where_the_walk_cycle_touches_the_ground():
    _, cycle, _, _, _ = motion.gait("moon")
    times = []
    for time, _ in sound.contacts(walk_scene("moon")):
        times.append(round(time, 3))
    assert times[0] == round(cycle / 2, 3)
    assert round(times[1] - times[0], 3) == round(cycle / 2, 3)


def high_share(signal, high):
    power = np.abs(np.fft.rfft(signal)) ** 2
    return power[high].sum() / power.sum()


def test_moon_has_no_airborne_highs_and_earth_does():
    moon = sound.mix(walk_scene("moon"), 6.0)
    earth = sound.mix(walk_scene("earth"), 6.0)
    freqs = np.fft.rfftfreq(len(moon), 1 / sound.RATE)
    high = freqs > 3000
    assert high_share(moon, high) * 50 < high_share(earth, high)


def test_space_without_ground_is_silent():
    data = walk_scene("none")
    assert not np.any(sound.mix(data, 2.0))
