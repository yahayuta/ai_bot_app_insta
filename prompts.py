"""Prompt building for image generation and captions.

Everything the bot draws is an original concept: no existing characters,
real people, brands or living artists' names. Subjects lean "surreal and
oddly satisfying" to match the account's reels, while art styles stay varied.
"""
import random
from datetime import datetime, timezone

# --- Subjects: who / what is in the picture -------------------------------

SUBJECTS = [
    "a whale made of drifting clouds", "a fox whose tail is a glowing paper lantern",
    "a snail carrying a tiny city on its shell", "a lighthouse keeper the size of a teacup",
    "a robot gardener watering a single giant flower", "a cat-shaped hot air balloon",
    "a koi fish swimming through the night sky", "a library growing inside a hollow tree",
    "a train made of stacked teacups", "an owl wearing a tiny knitted scarf",
    "a jellyfish made of stained glass", "a mountain shaped like a sleeping dog",
    "a tiny bakery inside a seashell", "a deer with antlers made of blooming cherry branches",
    "a vending machine that sells bottled weather", "a staircase spiraling up into the clouds",
    "a turtle carrying a floating island", "a lantern-lit market on the back of a giant frog",
    "a hedgehog knitting a sweater by the fire", "an astronaut fishing from the moon",
    "a greenhouse full of tiny planets", "a bicycle with wings made of maple leaves",
    "a moon-shaped bakery floating over the sea", "a penguin delivering mail on an ice floe",
    "a castle built from sugar cubes", "a bus stop at the bottom of the ocean",
    "a dragon made of folded origami paper", "a teapot-shaped cottage in a meadow",
    "a rabbit tending a garden of glowing mushrooms", "a clockwork bird building a nest of gears",
    "a city of tiny houses on a giant open book", "a polar bear selling ice cream in the desert",
    "a lighthouse made of glass beaming rainbows", "a giant snow globe holding a summer village",
    "a mechanical whale swimming through city streets", "a field of umbrellas floating upward",
    "a tiny ramen stall on a lily pad", "a squirrel astronaut planting an acorn on Mars",
    "an underwater train station with jellyfish lamps", "a Ferris wheel made of soap bubbles",
]

SETTINGS = [
    "on a rainy backstreet at night", "at golden hour over a quiet sea",
    "in a misty bamboo forest", "under a sky full of shooting stars",
    "in a snowy mountain village", "in a sunflower field at dusk",
    "inside an abandoned train station overgrown with moss", "above a sea of clouds at dawn",
    "in a cozy room lit by candles", "on a tiny island in a calm lake",
    "in a neon-lit alley after the rain", "in an autumn forest full of red leaves",
    "on a desert dune under a huge moon", "in a quiet countryside with rice fields",
    "deep under the ocean among coral reefs", "on a rooftop overlooking a sleeping city",
]

# Region names only flavor the scenery for the LLM-written concept.
REGIONS = [
    "North America", "South America", "East Asia", "Europe", "Africa", "Oceania",
    "the Middle East", "Antarctica", "Central America", "the Caribbean",
    "the Arctic Circle", "the Amazon Rainforest", "the Himalayas",
    "the Balkans", "Scandinavia", "Southeast Asia",
]

# --- Art styles: kept varied ("daily AI art in random styles") -------------
# No studios, franchises or living artists. Long-established movements and
# public-domain-era painters only.

ART_STYLES = [
    "watercolor painting", "Chinese ink wash painting", "ukiyo-e woodblock print",
    "oil painting", "gouache painting", "colored pencil drawing", "crayon drawing",
    "chalk drawing on a blackboard", "colored charcoal drawing", "ballpoint pen drawing",
    "linocut print", "screen print", "hand-colored etching", "pastel drawing", "papercut art",
    "storybook illustration", "vintage 1960s illustration", "vintage 1980s illustration",
    "anime-style illustration", "manga panel style", "kawaii sticker art",
    "16-bit retro game pixel art", "vector illustration", "isometric diorama",
    "low poly 3D art", "cute 3D clay render", "ceramic sculpture", "felt wool miniature",
    "stained glass", "ancient Roman mosaic", "ancient Egyptian papyrus painting",
    "Art Nouveau poster", "impressionist painting", "post-impressionist painting with thick swirling brushstrokes",
    "baroque painting", "cubist painting", "surrealist painting", "pop art",
    "Bauhaus poster", "risograph print", "graffiti mural", "steampunk illustration",
    "cyberpunk digital painting", "hyperrealistic photograph", "cinematic film still",
    "tilt-shift miniature photograph", "glitch art", "punk zine collage",
    "embroidery on linen", "Y2K style graphics",
]

LIGHTING = [
    "soft morning light", "golden hour light", "blue hour light", "warm candlelight",
    "moonlight", "neon glow", "dramatic rim light", "gentle backlight",
    "volumetric light rays", "soft studio light", "lantern light",
]

COMPOSITIONS = [
    "close-up", "wide establishing shot", "medium shot", "bird's-eye view",
    "low-angle view", "symmetrical composition", "centered composition",
    "rule-of-thirds composition", "shallow depth of field",
]

MOODS = [
    "whimsical", "dreamy", "peaceful", "mysterious", "nostalgic", "cozy",
    "playful", "melancholic", "magical", "serene", "adventurous",
]

NEGATIVE_TERMS = [
    "blurry", "low quality", "pixelated", "watermark", "signature", "text",
    "logo", "deformed", "bad anatomy", "extra limbs", "extra fingers",
    "malformed hands", "duplicate", "cropped", "out of frame", "jpeg artifacts",
]

ORIGINALITY_RULE = (
    "Original artwork only: no text, no logos, no watermarks, "
    "no real people and no existing characters."
)

# Prints and sketches tend to come back as a small picture on blank paper.
FULL_FRAME_RULE = (
    "The scene fills the whole image from edge to edge: "
    "no white margins, borders, frames or visible paper edges."
)

# --- Hashtags -------------------------------------------------------------

BASE_HASHTAGS = ["#aiart", "#digitalart", "#surrealart"]
EXTRA_HASHTAGS = [
    "#aiartwork", "#dreamscape", "#fantasyart", "#aiartcommunity",
    "#imagination", "#artoftheday", "#whimsicalart", "#cuteart",
]
STYLE_HASHTAGS = {
    "watercolor": "#watercolor", "ink": "#inkart", "ukiyo-e": "#ukiyoe",
    "oil": "#oilpainting", "gouache": "#gouache", "pencil": "#pencildrawing",
    "pixel": "#pixelart", "anime": "#animeart", "manga": "#mangaart",
    "3D": "#3dart", "clay": "#clayart", "stained glass": "#stainedglass",
    "mosaic": "#mosaic", "Art Nouveau": "#artnouveau", "impressionist": "#impressionism",
    "cubist": "#cubism", "surrealist": "#surrealism", "pop art": "#popart",
    "miniature": "#miniature", "embroidery": "#embroidery",
    "papercut": "#paperart", "isometric": "#isometricart", "linocut": "#printmaking",
}
PROVIDER_HASHTAGS = {
    "openai": "#gptimage2", "gemini": "#geminiai", "stability": "#stablediffusion",
}


def _article(word):
    return "an" if word[:1].lower() in "aeiou" else "a"


def subject_of_the_day(today=None):
    """
    Walk through SUBJECTS one per day, so no subject repeats until all were used.

    The bot keeps no state between runs, so the date picks the subject. Retries
    and manual runs on the same (UTC) day get the same subject.
    """
    today = today or datetime.now(timezone.utc).date()
    return SUBJECTS[today.toordinal() % len(SUBJECTS)]


def pick_subject(rng=random, today=None):
    """The day's subject plus a setting, e.g. 'a whale made of clouds at golden hour...'."""
    return f"{subject_of_the_day(today)} {rng.choice(SETTINGS)}"


def pick_style(rng=random):
    return rng.choice(ART_STYLES)


def build_image_prompt(subject, art_style, provider, rng=random):
    """
    Build one coherent prompt. Returns (prompt, negative_prompt).

    provider: "stability" (comma keywords, uses the negative prompt),
    "openai" or "gemini" (plain sentences; negative prompt is unused).
    """
    lighting = rng.choice(LIGHTING)
    composition = rng.choice(COMPOSITIONS)
    mood = rng.choice(MOODS)
    negative = ", ".join(NEGATIVE_TERMS)

    if provider == "stability":
        prompt = f"{subject}, {art_style}, {lighting}, {composition}, {mood} mood, highly detailed"
    else:
        prompt = (
            f"{subject[0].upper() + subject[1:]}, as {_article(art_style)} {art_style}. "
            f"{lighting.capitalize()}, {composition}, a {mood} mood. "
            f"{FULL_FRAME_RULE} {ORIGINALITY_RULE}"
        )
    return prompt, negative


def concept_request(rng=random, today=None):
    """
    Message for the text model (OpenAI flow) to invent one original scene.
    The model answers with a single visual sentence used as the subject.
    """
    seed = subject_of_the_day(today)
    region = rng.choice(REGIONS)
    return (
        "Invent one original, surreal but charming scene for an illustration, "
        f"with scenery inspired by {region}. Use this as loose inspiration: {seed}. "
        "Describe only what is visible, in one sentence of at most 35 words. "
        "Do not name or depict real people, celebrities, brands, or characters from "
        "existing anime, games, films or books. Return only the sentence."
    )


def caption_request(subject):
    """Instruction for the vision model that writes the Instagram caption text."""
    return (
        "Write an English Instagram caption for this image. "
        "Line 1: a short hook of at most 8 words with one emoji. "
        "Line 2: one short sentence about the scene. "
        "Line 3: a short question that invites comments. "
        "Keep it under 220 characters in total. No hashtags. "
        "Do not mention AI tools, real people, brands or existing characters. "
        f"For context, the scene is: {subject}. Return only the caption text."
    )


def build_hashtags(art_style, provider, rng=random):
    tags = list(BASE_HASHTAGS)
    for key, tag in STYLE_HASHTAGS.items():
        if key.lower() in art_style.lower():
            tags.append(tag)
            break
    tags += rng.sample(EXTRA_HASHTAGS, 3)
    tags.append("#aigenerated")
    if provider in PROVIDER_HASHTAGS:
        tags.append(PROVIDER_HASHTAGS[provider])
    return " ".join(dict.fromkeys(tags))


def build_caption(text, art_style, provider, rng=random):
    return f"{text.strip()}\n\n{build_hashtags(art_style, provider, rng)}"
