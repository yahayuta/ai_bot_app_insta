"""Prompt building: original subjects only, coherent prompts, useful hashtags."""
import random

import main
import prompts

# Words that would point the model at existing IP or real people.
BANNED = [
    "naruto", "one piece", "pokemon", "pokémon", "conan", "doraemon", "ghibli",
    "pixar", "disney", "marvel", "politician", "actor", "actress", "celebrity",
    "influencer", "youtuber", "athlete",
]


def _all_text():
    pools = [prompts.SUBJECTS, prompts.SETTINGS, prompts.ART_STYLES,
             prompts.LIGHTING, prompts.COMPOSITIONS, prompts.MOODS]
    return " ".join(" ".join(pool) for pool in pools).lower()


def test_pools_contain_no_existing_ip_or_real_people():
    text = _all_text()
    for word in BANNED:
        assert word not in text, word


def test_old_ip_lists_are_gone():
    assert not hasattr(main, "cartoons")
    assert not hasattr(main, "topic")


def test_sentence_prompt_is_coherent_and_carries_originality_rule():
    rng = random.Random(1)
    prompt, _ = prompts.build_image_prompt("a fox with a lantern tail in a misty forest",
                                           "watercolor painting", "openai", rng)
    assert prompt.startswith("A fox with a lantern tail")
    assert "watercolor painting" in prompt
    assert prompts.ORIGINALITY_RULE in prompt
    for junk in ["8k", "trending on artstation", "unreal engine", "landscape orientation"]:
        assert junk not in prompt.lower()


def test_stability_prompt_uses_keywords_and_negative_prompt():
    prompt, negative = prompts.build_image_prompt("a castle built from sugar cubes",
                                                  "pixel art", "stability", random.Random(2))
    assert prompt.startswith("a castle built from sugar cubes, pixel art,")
    assert "watermark" in negative
    assert len(negative.split(", ")) == len(set(negative.split(", ")))


def test_generate_enhanced_prompt_maps_legacy_names():
    prompt, _ = main.generate_enhanced_prompt("a koi fish in the sky", "oil painting", "dalle")
    assert prompts.ORIGINALITY_RULE in prompt


def test_hashtags_include_style_and_provider_without_duplicates():
    tags = prompts.build_hashtags("ukiyo-e woodblock print", "gemini").split()
    assert "#aiart" in tags and "#ukiyoe" in tags and "#geminiai" in tags
    assert len(tags) == len(set(tags))
    assert "#api" not in tags and "#texttoimage" not in tags


def test_caption_puts_hashtags_after_text():
    caption = prompts.build_caption("Tiny bakery, big dreams 🐚\n", "watercolor painting",
                                    "openai")
    text, tags = caption.split("\n\n")
    assert text == "Tiny bakery, big dreams 🐚"
    assert "#watercolor" in tags and "#gptimage2" in tags


def test_caption_request_forbids_names_and_hashtags():
    request = prompts.caption_request("a whale made of clouds").lower()
    assert "no hashtags" in request
    assert "real people" in request and "existing characters" in request


def test_invent_concept_falls_back_to_local_subject(monkeypatch):
    class Boom:
        def create(self, **kwargs):
            raise RuntimeError("openai down")

    class Chat:
        completions = Boom()

    class FakeOpenAI:
        chat = Chat()

    monkeypatch.setattr(main, "openai", FakeOpenAI())
    concept = main.invent_concept()
    assert any(concept.startswith(subject) for subject in prompts.SUBJECTS)


def test_random_subject_skips_excluded_and_never_runs_dry():
    exclude = prompts.SUBJECTS[1:]
    assert prompts.random_subject(exclude=exclude) == prompts.SUBJECTS[0]
    assert prompts.random_subject(exclude=prompts.SUBJECTS) in prompts.SUBJECTS


def test_base_subject_is_used_by_both_flows():
    base = prompts.SUBJECTS[3]
    assert prompts.pick_subject(base=base).startswith(base)
    assert base in prompts.concept_request(base=base)


def test_sentence_prompt_asks_for_a_full_frame():
    prompt, _ = prompts.build_image_prompt("a fox", "hand-colored etching", "gemini", random.Random(1))
    assert prompts.FULL_FRAME_RULE in prompt


def test_photo_styles_are_not_tagged_as_photography():
    for style in prompts.ART_STYLES:
        assert "#photography" not in prompts.build_hashtags(style, "openai")


def test_content_tags_come_first_and_total_is_capped():
    answer = "Midnight snacks, anyone? 🐸\nA frog carries a market.\nWhat would you buy?\nTAGS: Frog, night market, #paper-lantern, extra"
    text, tags = prompts.build_caption(answer, "watercolor painting", "gemini").split("\n\n")
    assert "TAGS" not in text and text.endswith("What would you buy?")
    assert tags.split() == ["#frog", "#nightmarket", "#paperlantern", "#watercolor", "#aiart"]


def test_never_more_than_five_hashtags():
    for style in prompts.ART_STYLES:
        for answer in ["Hi", "Hi #one #two\nTAGS: aaa, bbb, ccc, ddd", "Hi\n#aaa #bbb #ccc #ddd"]:
            assert 3 <= prompts.build_caption(answer, style, "openai").count("#") <= 5


def test_ordinary_text_is_not_mistaken_for_tags():
    text = "Tiny vintage tags everywhere 🏷️\nWhich is yours?"
    assert prompts.split_tags(text) == (text, [])


def test_carousel_styles_are_known_and_from_different_groups():
    for seed in range(20):
        styles = prompts.pick_carousel_styles(random.Random(seed))
        assert len(set(styles)) == 4
        assert set(styles) <= set(prompts.ART_STYLES)


def test_carousel_caption_numbers_match_the_slides():
    caption = prompts.build_carousel_caption("Hook 🦊\nA fox.\nTAGS: fox, lantern, forest",
                                             ["oil painting", "stained glass", "papercut art"])
    assert "1. Oil painting\n2. Stained glass\n3. Papercut art" in caption
    assert "Which one is your favorite: 1, 2 or 3?" in caption
    assert caption.endswith("#fox #lantern #forest #aiart #surrealart")


def test_scene_ending_with_a_period_joins_the_style_cleanly():
    prompt, _ = prompts.build_image_prompt("An owl sits on a palm under pastel hues.",
                                           "impressionist painting", "gemini", random.Random(1))
    assert prompt.startswith("An owl sits on a palm under pastel hues, as an impressionist painting.")


def test_carousel_leaves_out_crayon():
    assert "crayon drawing" not in [style for group in prompts.CAROUSEL_STYLE_GROUPS for style in group]
