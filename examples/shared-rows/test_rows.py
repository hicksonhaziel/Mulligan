a = [dict(x=0) for _ in range(3)]
b = a
c = list(a)


def test_edit():
    for row in a:
        row["x"] = 1


def test_contains():
    assert 0 in [row["x"] for row in b]
