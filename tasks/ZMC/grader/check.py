import sys

sys.path.insert(0, sys.argv[1])
from mpmath import mp
from mpmath.sampled_curve import SampledCurve


def rejects(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_R1_F1():
    ctx = mp.clone()
    ctx.dps = 70
    left = "1"
    right = "1." + "0" * 48 + "2"
    middle = "1." + "0" * 48 + "1"
    points = [(left, "2"), (right, "8"), ("2", "20")]
    curve = SampledCurve(points, ctx)
    points[0] = ("1", "99")
    assert curve.at(left) == 2
    assert curve.at(right) == 8
    assert ctx.almosteq(curve.at(middle), 5, rel_eps=ctx.mpf("1e-19"))
    assert curve.at(2) == 20


def test_R1_F2():
    rejects(SampledCurve, [(0, 1)])
    rejects(SampledCurve, [(0, 1), (0, 2)])
    rejects(SampledCurve, [(0, 1), (1, "inf")])
    curve = SampledCurve([(0, 1), (1, 2)])
    for value in [-1, 2, "nan", "bad"]:
        rejects(curve.at, value)


def test_R2_F1():
    curve = SampledCurve([(0, 0), (2, 4), (4, 4)])
    assert curve.integral(0, 4) == 12
    assert curve.integral(4, 0) == -12
    assert curve.integral(2, 2) == 0
    rejects(curve.integral, 0, 5)


def test_R2_X1():
    ctx = mp.clone()
    ctx.dps = 80
    unit = ctx.mpf("1e-50")
    x = lambda factor: ctx.fadd(1, ctx.fmul(factor, unit))
    curve = SampledCurve([(x(0), 0), (x(2), 4), (x(4), 4)], ctx)
    area = curve.integral(x(1), x(3))
    assert ctx.almosteq(ctx.fdiv(area, unit), 7, rel_eps=ctx.mpf("1e-27"))


def test_R3_F1():
    curve = SampledCurve([(0, 0), (2, 4), (4, 4)], gaps=[1])
    rejects(curve.at, 3)
    assert curve.at(2) == curve.at(4) == 4
    rejects(lambda: SampledCurve([(0, 0), (2, 4)], gaps=[1]))
    rejects(lambda: SampledCurve([(0, 0), (2, 4)], gaps=[True]))


def test_R3_X1():
    curve = SampledCurve([(0, 0), (2, 4), (4, 4), (6, 6)], gaps=[1])
    assert curve.integral(1, 2) == 3
    assert curve.integral(6, 4) == -10
    assert curve.integral(3, 3) == 0
    rejects(curve.integral, 1, 3)
    rejects(curve.integral, 5, 3)
    rejects(curve.integral, 2, 4)


def test_R4_F1():
    curve = SampledCurve([(0, 0), (2, 4), (4, 0)])
    cropped = curve.slice(1, 3)
    assert cropped.at(1) == cropped.at(3) == 2
    assert cropped.at(2) == 4
    assert cropped.integral(1, 3) == 6
    rejects(cropped.at, 0)
    rejects(curve.slice, 2, 2)


def test_R4_X1():
    curve = SampledCurve([(0, 0), (2, 4), (4, 8), (6, 12), (8, 16)], gaps=[2])
    cropped = curve.slice(3, 7)
    assert cropped.at(3) == 6 and cropped.at(7) == 14
    assert cropped.integral(3, 4) == 7 and cropped.integral(6, 7) == 13
    rejects(cropped.at, 5)
    rejects(cropped.integral, 4, 6)
    rejects(curve.slice, 5, 7)


def test_R5_F1():
    curve = SampledCurve([(0, 0), (2, 4)])
    adjusted = curve.transform(3, 1, 2, -1)
    assert adjusted.at(1) == -1 and adjusted.at(4) == 3 and adjusted.at(7) == 7
    assert curve.at(1) == 2
    rejects(curve.transform, 0, 0, 1, 0)


def test_R5_X1():
    curve = SampledCurve([(0, 0), (2, 2), (4, 4), (6, 6)], gaps=[0])
    adjusted = curve.transform(-2, 20, 1, 0)
    assert adjusted.at(8) == 6 and adjusted.at(16) == 2
    assert adjusted.integral(8, 16) == 32
    rejects(adjusted.at, 18)
    rejects(adjusted.integral, 16, 20)


def test_R6_F1():
    curve = SampledCurve([(0, 0), (2, 4)])
    assert curve.covered_integral(0, 2) == (4, 2)
    assert curve.covered_integral(2, 0) == (-4, 2)
    assert curve.covered_integral(1, 1) == (0, 0)
    rejects(curve.covered_integral, 0, 3)


def test_R6_X1():
    curve = SampledCurve([(0, 0), (2, 2), (4, 4), (6, 6)], gaps=[1])
    view = curve.slice(1, 5).transform(-2, 20, 1, 0)
    assert view.covered_integral(11, 17) == (6, 2)
    assert view.covered_integral(11, 14) == (mp.mpf("4.25"), 1)
    assert view.covered_integral(13, 15) == (0, 0)


def test_R7_F1():
    left = SampledCurve([(0, 0), (1, 2)])
    right = SampledCurve([(1, 2), (3, 6)])
    joined = left.join(right)
    assert joined.at(1) == 2 and joined.at(2) == 4
    assert joined.integral(0, 3) == 9
    rejects(left.join, SampledCurve([(1, 3), (3, 6)]))
    rejects(left.join, SampledCurve([(1, 2), (3, 6)], mp.clone()))


def test_R7_X1():
    original = SampledCurve([(0, 0), (1, 1), (2, 2), (3, 3), (4, 4)], gaps=[1, 2])
    left = original.slice(2, 4).transform(-1, 4, 1, 0)
    right = original.slice(0, 2).transform(-1, 4, 1, 0)
    joined = left.join(right)
    assert joined.at(2) == 2
    rejects(joined.at, "1.5")
    rejects(joined.at, "2.5")
    summaries = [left.covered_integral(0, 2), right.covered_integral(2, 4)]
    assert joined.covered_integral(0, 4) == tuple(map(sum, zip(*summaries))) == (4, 2)


if __name__ == "__main__":
    globals()["test_" + sys.argv[2]]()
