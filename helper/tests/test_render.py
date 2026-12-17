from anki_bar import mappings, render


def tones(segs):
    return [s["tone"] for s in segs]


def test_tone_segments_hskstory():
    html = '<span class="tone tone-3">nǐ</span> <span class="tone tone-3">hǎo</span>'
    assert render.tone_segments(html) == [{"text": "nǐ", "tone": 3}, {"text": "hǎo", "tone": 3}]
    assert render.tone_segments("nǐ") is None


def test_tone_segments_tone_n_class_and_chars():
    html = '<span class="tone1">一</span><span class="tone4">下</span>'
    assert render.tone_segments(html) == [{"text": "一", "tone": 1}, {"text": "下", "tone": 4}]


def test_pinyin_marks_and_numbers():
    assert tones(render.pinyin_segments("nǐ hǎo ma")) == [3, 3, 0]
    assert tones(render.pinyin_segments("ni3 hao3 ma5")) == [3, 3, 5]
    assert tones(render.pinyin_segments("lǜ")) == [4]
    assert [s["text"] for s in render.pinyin_segments("ni3 hao3")] == ["ni3", "hao3"]


def test_pinyin_punctuation_kept_as_tone_zero():
    segs = render.pinyin_segments("nǐ hǎo？")
    assert [s["text"] for s in segs] == ["nǐ", "hǎo", "？"]
    assert tones(segs) == [3, 3, 0]


def test_align_hanzi():
    assert tones(render.align_hanzi("你好", render.pinyin_segments("nǐ hǎo"))) == [3, 3]
    assert tones(render.align_hanzi("你好吗", render.pinyin_segments("nǐ hǎo"))) == [0, 0, 0]
    segs = render.align_hanzi("你好？", render.pinyin_segments("nǐ hǎo"))
    assert [s["text"] for s in segs] == ["你", "好", "？"]
    assert tones(segs) == [3, 3, 0]


def test_extract_audio_all_syntaxes(tmp_path):
    for n in ("a", "b", "c"):
        (tmp_path / f"{n}.mp3").write_bytes(b"x")
    html = ('[sound:a.mp3]<audio class="word-audio" src="b.mp3"></audio>'
            '<audio><source src="c.mp3"></audio>[sound:d.mp3]')
    assert render.extract_audio(html, tmp_path) == [str(tmp_path / f"{n}.mp3") for n in "abc"]


def test_simplify_html(tmp_path):
    html = ('<script>x</script><style>y</style><div onclick="z"><b>hi</b>'
            '<img src="p.png"><video src=v></video>[sound:a.mp3]</div>')
    out = render.simplify_html(html, tmp_path)
    assert "<b>hi</b>" in out
    assert f'src="file://{tmp_path}/p.png"' in out
    for bad in ("script", "onclick", "style", "video", "sound"):
        assert bad not in out


def test_strip_html():
    assert render.strip_html('<b>a</b>&nbsp;&amp; <span>b</span>[sound:x.mp3]') == "a & b"


def test_split_answer():
    assert render.split_answer("Q<hr id=answer>A") == "A"
    assert render.split_answer('Q<hr id="answer">A') == "A"
    assert render.split_answer("A") == "A"


def test_template_fields():
    fmt = "{{Hanzi}} {{#Audio}}{{Audio}}{{/Audio}} {{text:Meaning}} {{FrontSide}} {{^Ex}}{{/Ex}}"
    assert render.template_fields(fmt) == {"Hanzi", "Audio", "Meaning", "Ex"}


def test_roles_hskstory(deck_col):
    m = deck_col.models.by_name("HSKStory HSK 1 Recognition v1")
    t = m["tmpls"][0]
    mapping = mappings.BUILTIN["HSKStory HSK 1 Recognition v1"]
    front, back = render.roles(mapping, t["qfmt"], t["afmt"])
    assert front == ["word"]
    assert set(back) >= {"word", "reading", "meaning", "audio", "example",
                         "exampleReading", "exampleMeaning", "exampleAudio"}
    assert back[0] == "word"


def test_roles_reverse():
    mapping = mappings.BUILTIN["HSKStory HSK 1 Recognition v1"]
    front, back = render.roles(mapping, "{{Meaning}}", "{{FrontSide}}{{ToneHanzi}}{{TonePinyin}}")
    assert front == ["meaning"]
    assert back == ["word", "reading", "meaning"]


def test_roles_unmapped_front():
    mapping = mappings.BUILTIN["HSKStory HSK 1 Recognition v1"]
    assert render.roles(mapping, "{{Other}}", "{{Meaning}}") is None


def test_mappings_merged_override():
    name = "HSKStory HSK 1 Recognition v1"
    merged = mappings.merged({name: {"word": "Hanzi", "meaning": "X"}, "Other": {"word": "W"}})
    assert merged[name] == {"word": "Hanzi", "meaning": "X"}
    assert merged["Other"] == {"word": "W"}
    assert mappings.merged(None) == mappings.BUILTIN


def test_simplify_html_caps_image_size(tmp_path):
    out = render.simplify_html('<img src="big.svg"><img src="x.png" width="900" height="900">', tmp_path, max_image=120)
    import re
    imgs = re.findall(r"<img[^>]*>", out)
    assert len(imgs) == 2
    for tag in imgs:
        assert 'height="120"' in tag and "900" not in tag


def test_media_lists_images_and_videos_that_exist(tmp_path):
    from anki_bar import render
    for name in ("shot.webp", "clip.webm", "photo.png", "_deck-logo.svg"):
        (tmp_path / name).write_bytes(b"x")
    html = ('<img src="_deck-logo.svg"> <img src="photo.png"> <img src="gone.png">'
            '<video src="clip.webm" poster="shot.webp" controls></video> <img src="photo.png">')
    assert render.extract_media(html, tmp_path) == [
        {"kind": "image", "path": str(tmp_path / "photo.png"), "poster": None},
        {"kind": "video", "path": str(tmp_path / "clip.webm"), "poster": str(tmp_path / "shot.webp")},
    ]   # template images ("_…"), missing files and repeats left out


def test_strip_html_drops_ankis_speech_tag():
    from anki_bar import render
    assert render.strip_html('liúlì <span class="tts">[anki:tts lang=zh_CN]流利[/anki:tts]</span>') == "liúlì"
