from PIL import Image
import numpy as np
import sys


def read(p):
    return np.asarray(Image.open(p).convert("RGB"), dtype=np.int16)


def evaluate(a):
    a = a[:357]
    r = []
    for b in (a, a[:, ::-1]):
        d = np.abs(np.diff(b[:, :85], axis=1)).max(axis=2)
        e = (d[:, 1:-1] > 14) & (d[:, 1:-1] > 2.1 * np.maximum(d[:, :-2], d[:, 2:]))
        score = e.sum(0)
        x = score.argmax() + 2
        seam = np.minimum(
            np.abs(b[:, 1:81] - b[:, :80]).max(2),
            np.abs(b[:, 1:81] - b[:, 2:82]).max(2),
        )
        seam = (seam > 24) & (seam > np.abs(b[:, :80] - b[:, 2:82]).max(2) * 1.4)
        count = seam.sum(0)
        r.append((int(score.max()), int(x), int(count.max()), int(count.argmax() + 1)))
    return r


def scores(a):
    # Accumulate two-column line support in 72-row bands.
    best = (0, 0, 0, 0)
    for i, b in enumerate((a, a[:, ::-1])):
        d = np.abs(np.diff(b[:356, :122], axis=1)).max(axis=2)
        e = (d[:, 1:-1] > 22) & (d[:, 1:-1] > 1.65 * np.maximum(d[:, :-2], d[:, 2:]))
        y, x = np.where(e)
        x = x + 2
        for slope in [
            -0.75,
            -0.5,
            -0.375,
            -0.25,
            -0.16,
            -0.1,
            0.1,
            0.16,
            0.25,
            0.375,
            0.5,
            0.75,
        ]:
            dx = (x - y * slope + 280).round().astype(int)
            hist = np.bincount(dx + y // 72 * 720, minlength=3600).reshape(5, 720)
            a1 = hist + np.roll(hist, 1, axis=1)
            j = a1.argmax()
            best = max(best, (int(a1.flat[j]), i, slope, int(j // 720)))
    return best


def score(path):
    image = read(path)
    if image.shape != (448, 640, 3):
        raise ValueError("Expected native 640 x 448 screenshot")
    left, right = evaluate(image)
    return max(left[0], right[0]), max(left[2], right[2]), scores(image)[0]


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(path, *score(path))
