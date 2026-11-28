from io import BytesIO
from random import Random

from PIL import Image, ImageSequence

from tools.ui_demo_gif import Frame, encode_gif, fit_gif, merge_duplicates, thin_frames


def test_merge_consecutive_duplicates_and_sum_durations():
    red = Image.new("RGB", (8, 6), "red")
    blue = Image.new("RGB", (8, 6), "blue")
    frames = [Frame(red, 150), Frame(red.copy(), 1500, keyframe=True),
              Frame(blue, 150), Frame(red.copy(), 300)]

    merged = merge_duplicates(frames)

    assert merged == [Frame(red, 1650, keyframe=True), Frame(blue, 150), Frame(red, 300)]
    assert sum(frame.duration_ms for frame in merged) == sum(frame.duration_ms for frame in frames)

    with Image.open(BytesIO(fit_gif(frames, max_width=6))) as gif:
        assert gif.size == (6, 4)
        assert [frame.info["duration"] for frame in ImageSequence.Iterator(gif)] == [1650, 150, 300]


def test_thinning_retains_keyframes_endpoints_and_playback_time():
    frames = [Frame(Image.new("RGB", (4, 3), (index, 0, 0)), 150, keyframe=index == 1)
              for index in range(8)]

    thinned = thin_frames(frames, stride=4)

    assert [frame.image for frame in thinned] == [frames[index].image for index in (0, 1, 4, 7)]
    assert [frame.duration_ms for frame in thinned] == [150, 450, 450, 150]
    assert thinned[1].keyframe


def noisy_frames(count: int, *, keyframes: bool = False) -> list[Frame]:
    rng = Random(17)
    return [Frame(Image.frombytes("RGB", (64, 48), rng.randbytes(64 * 48 * 3)), 150, keyframes)
            for _ in range(count)]


def test_fit_reduces_frame_rate_to_meet_size_limit():
    frames = noisy_frames(12)
    budget = len(encode_gif(thin_frames(frames, stride=2), width=64))
    assert len(encode_gif(frames, width=64)) > budget

    data = fit_gif(frames, max_bytes=budget)

    assert len(data) <= budget
    with Image.open(BytesIO(data)) as gif:
        assert gif.size == (64, 48)
        assert 1 < gif.n_frames < len(frames)
        assert sum(frame.info["duration"] for frame in ImageSequence.Iterator(gif)) == 1800


def test_fit_reduces_width_when_all_frames_have_to_be_kept():
    frames = noisy_frames(3, keyframes=True)
    budget = len(encode_gif(frames, width=64)) * 2 // 3

    data = fit_gif(frames, max_bytes=budget)

    assert len(data) <= budget
    with Image.open(BytesIO(data)) as gif:
        assert gif.width < 64
        assert gif.height == round(48 * gif.width / 64)
        assert gif.n_frames == len(frames)
        assert sum(frame.info["duration"] for frame in ImageSequence.Iterator(gif)) == 450
