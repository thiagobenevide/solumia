import math

from esteira import scene3d_motion as motion


def test_struggle_starts_and_ends_at_rest_and_covers_every_joint():
    poses = motion.struggle_poses(2.0, 4.0, strength=1.0)
    assert poses[0][0] == 2.0 and poses[-1][0] == 4.0
    assert poses[0][1] == motion.pose(motion.REST) == poses[-1][1]
    middle = poses[1][1]
    assert set(middle) == set(motion.JOINTS)
    assert 25 <= middle["shoulder_l"][1] <= 85 and middle["shoulder_r"][1] < 0


def test_struggle_is_deterministic_and_scales_with_strength():
    soft = motion.struggle_poses(0, 1, strength=0.5, seed=3)[1][1]
    hard = motion.struggle_poses(0, 1, strength=1.0, seed=3)[1][1]
    assert soft["shoulder_l"][1] * 2 == hard["shoulder_l"][1]


def test_limp_pose_drops_the_head():
    start, end = motion.limp_poses(1, 3)
    assert start[0] == 1 and end[0] == 3 and end[1]["neck"][0] > 0


def test_leak_particles_travel_along_the_direction_and_stay_in_the_span():
    particles = motion.leak_particles(10, 14, strength=1.0, direction=(0, -2, 0))
    assert len(particles) == 8
    for item in particles:
        assert 10 <= item["t0"] < 14 and math.isclose(item["t1"] - item["t0"], motion.LEAK_LIFE)
        assert item["offset"][1] < 0


def test_orbit_keeps_the_radius_and_height():
    points = motion.orbit_points((0, -5, 1), (0, 0, 0), 90, 0, 2)
    last = points[-1][1]
    assert points[0][0] == 0 and points[-1][0] == 2
    assert math.isclose(last[0], 5, abs_tol=1e-6) and math.isclose(last[1], 0, abs_tol=1e-6)
    assert last[2] == 1


def test_toward_and_drift():
    assert motion.toward((0, -10, 0), (0, 0, 0), 0.5) == (0, -5, 0)
    assert motion.drift_end((0, 0, 0), (0, 0, 2), 1.0, 2) == (0, 0, 0.7)


def test_lunar_gait_is_slower_and_bouncier_than_on_earth():
    earth = motion.gait("earth")
    moon = motion.gait("moon")
    assert 1.4 < earth[0] < 1.7 and 0.55 < moon[0] < 0.7  # Froude 0.25: v = sqrt(Fr g L)
    assert moon[1] > earth[1] and moon[2] > earth[2]


def test_walk_moves_forward_with_opposite_legs():
    poses, path = motion.walk_poses(0, 4, gravity="moon")
    assert path[0][1] == 0 and path[-1][1] > 2.0
    for _, values in poses:
        assert values["hip_l"][0] == -values["hip_r"][0]
        assert values["knee_l"][0] >= 0 and values["knee_r"][0] >= 0
