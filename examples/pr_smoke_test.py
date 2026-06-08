def easy_to_review(value):
    return value + 1


def hard_to_review(a, b, c, d, e, f, g, h):
    total = 0
    values = [b, c, d, e]

    if a > 0:
        for item in values:
            if item > 2:
                if f > 3 and g > 1:
                    if h > 0:
                        total += item

    return total