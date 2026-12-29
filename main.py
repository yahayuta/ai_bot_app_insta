# --- Standard Library Imports ---
import json
import os  # For environment variables and file operations
import time  # For timestamping image files
import base64  # For encoding images for API requests
from concurrent.futures import ThreadPoolExecutor  # For parallel carousel images
from io import BytesIO  # For in-memory image operations

# --- Third-Party Imports ---
import requests  # type: ignore # For HTTP requests to APIs
from flask import Flask  # type: ignore # For web server and API endpoints
from PIL import Image, ImageDraw, ImageFont  # type: ignore # For image processing

# OpenAI (for text and image generation)
from openai import OpenAI  # type: ignore # For OpenAI API client

# Google Cloud & Gemini (for storage and vision models)
from google.cloud import storage  # For Google Cloud Storage
from google import genai  # For Gemini API
from google.genai import types  # type: ignore # For Gemini API types

from security import require_job_token  # X-Job-Token check for every endpoint
import prompts  # Original subjects, art styles, captions and hashtags

# --- Flask App Initialization ---
app = Flask(__name__)

# --- Environment Variables ---
# These should be set in your environment or .env file for security and flexibility.
PAGE_ACCESS_TOKEN = os.environ.get('INSTA_PAGE_ACCESS_TOKEN', '')  # Instagram page access token
VERIFY_TOKEN = os.environ.get('INSTA_PAGE_VERIFY_TOKEN', '')      # Webhook verification token
BUSINESS_ACCOUNT_ID = os.environ.get('INSTA_BUSINESS_ACCOUNT_ID', '')  # Instagram business account ID
STABILITY_KEY = os.environ.get('STABILITY_KEY', '')              # Stability AI API key
# Stable Image Core (REST). The old gRPC SDXL engine (stable-diffusion-xl-1024-v1-0) was retired.
STABILITY_CORE_URL = "https://api.stability.ai/v2beta/stable-image/generate/core"
openai = OpenAI(api_key=os.environ.get('OPENAI_TOKEN', ''))       # OpenAI API client
OPENAI_MODEL = 'gpt-4o-mini'                                     # OpenAI model to use
# gemini-2.5-flash was retired on Vertex AI (2026-10-20); gemini-3.8-flash is Google's replacement
GEMINI_CAPTION_MODEL = os.environ.get('GEMINI_CAPTION_MODEL', 'gemini-3.8-flash')
THREADS_API_TOKEN = os.environ.get('THREADS_API_TOKEN', '')      # Threads API token
THREADS_USER_ID = os.environ.get('THREADS_USER_ID', '')          # Threads user ID

# --- Prompt Tuning Configuration ---
# Environment variables for fine-tuning prompt generation
ENABLE_ENHANCED_PROMPTS = os.environ.get('ENABLE_ENHANCED_PROMPTS', 'true').lower() == 'true'
ENABLE_NEGATIVE_PROMPTS = os.environ.get('ENABLE_NEGATIVE_PROMPTS', 'true').lower() == 'true'
ENABLE_AB_TESTING = os.environ.get('ENABLE_AB_TESTING', 'false').lower() == 'true'
PROMPT_COMPLEXITY_LEVEL = int(os.environ.get('PROMPT_COMPLEXITY_LEVEL', '2'))  # 1=simple, 2=enhanced, 3=complex

# Prompt performance tracking
prompt_performance = {
    'stability': {'enhanced': 0, 'simple': 0},
    'dalle': {'enhanced': 0, 'simple': 0},
    'imagen': {'enhanced': 0, 'simple': 0}
}

# --- Prompt building ---
# Subjects, styles, captions and hashtags live in prompts.py. Everything drawn is
# an original concept (no existing characters, real people or brands).

def generate_enhanced_prompt(base_subject, art_style, prompt_type="stability"):
    """
    Build a prompt for the given provider. Kept for backward compatibility.

    prompt_type: "stability", "dalle"/"openai" or "imagen"/"gemini".
    Returns (prompt, negative_prompt).
    """
    provider = {"dalle": "openai", "imagen": "gemini"}.get(prompt_type, prompt_type)
    if not ENABLE_ENHANCED_PROMPTS:
        return f"{base_subject}, {art_style}. {prompts.ORIGINALITY_RULE}", ", ".join(prompts.NEGATIVE_TERMS)
    return prompts.build_image_prompt(base_subject, art_style, provider)

# --- Flask Endpoints ---

@app.route('/stability_post_insta', methods=['GET'])
@require_job_token
def stability_post_insta():
    """
    Generate an image using Stability AI based on an original subject and art style,
    upload it to Google Cloud Storage, generate a caption using Gemini vision model,
    and post to Instagram and Threads.
    """
    print("--- Starting Stability AI Post to Instagram ---")
    # Pick an original subject and an art style for the image generation
    picked_subject = prompts.pick_subject(base=choose_subject())
    picked_style = prompts.pick_style()
    print(f"Picked subject: {picked_subject}, Picked style: {picked_style}")

    # Generate enhanced prompt for Stability AI
    my_prompt, negative_prompt = generate_enhanced_prompt(picked_subject, picked_style, "stability")
    print(f"Enhanced prompt: {my_prompt}")
    print(f"Negative prompt: {negative_prompt}")

    current_time = int(time.time())
    current_time_string = str(current_time)
    image_path = f"/tmp/image_{BUSINESS_ACCOUNT_ID}_{current_time_string}.png"

    # Sentence-style prompt for the OpenAI fallback
    fallback_prompt, _ = generate_enhanced_prompt(picked_subject, picked_style, "openai")

    try:
        provider = generate_stability_post_image(my_prompt, negative_prompt, fallback_prompt, image_path)
    except Exception as e:
        print(f"Failed to generate image from all providers: {e}")
        return f"Error: No image generated ({e})", 500

    try:
        # Uploads a file to the Google Cloud Storage bucket
        print("Uploading image to Google Cloud Storage...")
        image_url = upload_to_bucket(current_time_string, image_path, "ai-bot-app-insta")
        print(f"Image uploaded to GCS: {image_url}")

        # Generate caption using vision model
        print("Generating caption...")
        ai_response = generate_caption(image_path, image_url, picked_subject)
        print(f"Generated caption: {ai_response}")

        caption = prompts.build_caption(ai_response, picked_style, provider)

        print("Posting to Instagram...")
        exec_instagram_post(image_url, caption)
        print("Posting to Threads...")
        post_to_threads_safely(image_url, caption)
    finally:
        print("Removing temporary image file...")
        remove_img_file(image_path)

    print("--- Finished Stability AI Post to Instagram ---")
    return "ok", 200

@app.route('/openai_post_insta', methods=['GET'])
@require_job_token
def openai_post_insta():
    """
    Use OpenAI to invent an original scene, generate an image with
    GPT Image, upload to Google Cloud Storage,
    generate a caption with Gemini, and post to Instagram and Threads.
    """
    print("--- Starting OpenAI Post to Instagram ---")
    # Ask the text model for one original scene (falls back to the local subject list)
    picked_subject = invent_concept()
    print(f"Picked subject: {picked_subject}")

    # Generate enhanced prompt for OpenAI GPT Image
    picked_style = prompts.pick_style()
    my_prompt, _ = generate_enhanced_prompt(picked_subject, picked_style, "openai")
    print(f"Enhanced OpenAI GPT Image prompt: {my_prompt}")

    # generate image by openai
    print("Generating image with OpenAI GPT Image...")
    current_time = int(time.time())
    current_time_string = str(current_time)

    # save image as file
    image_path = f"/tmp/image_{BUSINESS_ACCOUNT_ID}_{current_time_string}.png"
    try:
        generate_openai_image_file(my_prompt, image_path)
    except Exception as e:
        print(f"Error generating OpenAI image: {e}")
        return "No image generated", 500

    # Uploads a file to the Google Cloud Storage bucket
    print("Uploading image to Google Cloud Storage...")
    image_url = upload_to_bucket(current_time_string, image_path, "ai-bot-app-insta")
    print(f"Image uploaded to GCS: {image_url}")

    # Generate caption using vision model
    print("Generating caption...")
    ai_response = generate_caption(image_path, image_url, picked_subject)
    print(f"Generated caption: {ai_response}")

    caption = prompts.build_caption(ai_response, picked_style, "openai")
    
    print("Posting to Instagram...")
    exec_instagram_post(image_url, caption)
    print("Posting to Threads...")
    post_to_threads_safely(image_url, caption)

    print("Removing temporary image file...")
    remove_img_file(image_path)

    print("--- Finished OpenAI Post to Instagram ---")
    return "ok", 200

RECENT_SUBJECTS_BUCKET = "ai-bot-app-insta"
RECENT_SUBJECTS_BLOB = "state/recent_subjects.json"
RECENT_SUBJECTS_LIMIT = 20


def choose_subject():
    """
    Pick a random subject that was not used in the last RECENT_SUBJECTS_LIMIT picks.

    The history is a small JSON file in Cloud Storage. If it cannot be read or
    written, the pick is simply random; this step must never fail the post.
    """
    recent, blob = [], None
    try:
        blob = storage.Client().bucket(RECENT_SUBJECTS_BUCKET).blob(RECENT_SUBJECTS_BLOB)
        if blob.exists():
            recent = [str(item) for item in json.loads(blob.download_as_text())]
    except Exception as e:  # noqa: BLE001 - fall back to a plain random pick
        print(f"WARNING: could not read recent subjects: {e}")
    subject = prompts.random_subject(exclude=recent)
    if blob is not None:
        try:
            history = (recent + [subject])[-RECENT_SUBJECTS_LIMIT:]
            blob.upload_from_string(json.dumps(history), content_type="application/json")
        except Exception as e:  # noqa: BLE001 - the post matters more than the history
            print(f"WARNING: could not save recent subjects: {e}")
    print(f"Chosen base subject: {subject}")
    return subject


def invent_concept():
    """
    Ask the OpenAI text model for one original scene sentence.
    Falls back to a locally built subject if the call fails or returns nothing.
    """
    base = choose_subject()
    try:
        result = openai.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{"role": "user", "content": prompts.concept_request(base=base)}],
        )
        concept = (result.choices[0].message.content or "").strip().strip('"')
        if concept:
            return concept
        print("WARNING: OpenAI returned an empty concept, using local subject")
    except Exception as e:  # noqa: BLE001 - never fail the post because of this step
        print(f"WARNING: OpenAI concept generation failed, using local subject: {e}")
    return prompts.pick_subject(base=base)


def crop_to_portrait(image_path, ratio=4 / 5):
    """Center-crop a taller image to 4:5, the tallest ratio Instagram feed posts accept."""
    img = Image.open(image_path)
    width, height = img.size
    target_height = int(width / ratio)
    if height > target_height:
        top = (height - target_height) // 2
        img = img.crop((0, top, width, top + target_height))
        img.save(image_path)
        print(f"Cropped image to {width}x{target_height}")


def get_genai_client():
    """
    Gemini client.

    With GOOGLE_GENAI_USE_VERTEXAI=true the call goes through Vertex AI and is billed to the
    Google Cloud project (auth = Cloud Run service account, no API key). Otherwise it uses the
    AI Studio key in GEMINI_API_KEY (prepaid credits).
    """
    if os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "").strip().lower() in ("true", "1"):
        return genai.Client(
            vertexai=True,
            project=os.environ.get("GOOGLE_CLOUD_PROJECT"),
            location=os.environ.get("GOOGLE_CLOUD_LOCATION", "global"),
        )
    return genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))


def generate_gemini_image(prompt, image_path):
    """
    Generate an image using Gemini 3.1 Flash Image (Google).
    """
    client = get_genai_client()
    result = client.models.generate_content(
        model="gemini-3.1-flash-image",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(
                aspect_ratio="4:5",
            ),
        ),
    )
    img = None
    if result and getattr(result, "parts", None):
        for part in result.parts:
            if getattr(part, "inline_data", None):
                img = part.as_image()
                break

    if not img:
        raise RuntimeError("No image generated by Gemini 3.1 Flash Image")

    img.save(image_path)
    print(f"Image saved to {image_path}")


def generate_openai_image_file(prompt, image_path):
    """
    Generate an image using OpenAI GPT Image and save it to image_path.
    """
    try:
        response = openai.images.generate(
            model="gpt-image-2",
            prompt=prompt,
            n=1,
            size="1024x1536",
        )
    except Exception as e:  # noqa: BLE001 - retry with the square size
        print(f"WARNING: portrait size failed, retrying square: {e}")
        response = openai.images.generate(
            model="gpt-image-2",
            prompt=prompt,
            n=1,
            size="1024x1024",
        )
    image_data_b64 = response.data[0].b64_json
    if not image_data_b64:
        raise RuntimeError("No base64 image data returned from OpenAI GPT Image API")

    image_bytes = base64.b64decode(image_data_b64)
    with open(image_path, "wb") as file:
        file.write(image_bytes)
    print(f"Image saved to {image_path}")
    crop_to_portrait(image_path)


def generate_stability_image(prompt, negative_prompt, image_path):
    """
    Generate an image with Stability AI Stable Image Core (REST v2beta) at 4:5.
    Raises RuntimeError on any non-success response.
    """
    response = requests.post(
        STABILITY_CORE_URL,
        headers={"authorization": f"Bearer {STABILITY_KEY}", "accept": "image/*"},
        files={"none": ""},
        data={
            "prompt": prompt,
            "negative_prompt": negative_prompt,
            "aspect_ratio": "4:5",
            "output_format": "png",
        },
        timeout=120,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Stability API error {response.status_code}: {response.text[:300]}")
    finish_reason = response.headers.get("finish-reason", "SUCCESS")
    if finish_reason != "SUCCESS":
        raise RuntimeError(f"Stability image not usable (finish-reason: {finish_reason})")
    with open(image_path, "wb") as file:
        file.write(response.content)
    print(f"Image saved to {image_path}")


def generate_stability_post_image(prompt, negative_prompt, fallback_prompt, image_path):
    """
    Generate an image for /stability_post_insta.

    Tries Stable Image Core first and falls back to OpenAI GPT Image if it fails
    (retired engine, moderation, credits, network...). Returns 'stability' or 'openai'.
    """
    try:
        print("Generating image with Stability AI Stable Image Core...")
        generate_stability_image(prompt, negative_prompt, image_path)
        print("Image generation complete with Stability AI.")
        return "stability"
    except Exception as stability_error:
        print(f"WARNING: Stability image generation failed, falling back to OpenAI: {stability_error}")

    print("Generating fallback image with OpenAI GPT Image...")
    generate_openai_image_file(fallback_prompt, image_path)
    print("Fallback image generation complete with OpenAI.")
    return "openai"


def generate_imagen_post_image(prompt, image_path):
    """
    Generate an image for /imagen_post_insta.

    Tries Gemini first and falls back to OpenAI GPT Image if Gemini fails
    (e.g., 402 RESOURCE_EXHAUSTED / depleted credits, quota, or network issues).
    Returns provider name ('gemini' or 'openai').
    """
    try:
        print("Generating image with Gemini 3.1 Flash Image...")
        generate_gemini_image(prompt, image_path)
        print("Image generation complete with Gemini.")
        return "gemini"
    except Exception as gemini_error:
        print(f"WARNING: Gemini image generation failed, falling back to OpenAI: {gemini_error}")

    print("Generating fallback image with OpenAI GPT Image...")
    generate_openai_image_file(prompt, image_path)
    print("Fallback image generation complete with OpenAI.")
    return "openai"


@app.route('/imagen_post_insta', methods=['GET'])
@require_job_token
def imagen_post_insta():
    """
    Generate an image using Google Imagen (with OpenAI fallback), upload to Google Cloud Storage,
    generate a caption with vision model, and post to Instagram and Threads.
    """
    print("--- Starting Imagen Post to Instagram ---")
    # Let the text model write one coherent scene, then pick an art style
    picked_subject = invent_concept()
    picked_style = prompts.pick_style()
    print(f"Picked subject: {picked_subject}, Picked style: {picked_style}")

    # Generate enhanced prompt for Gemini / GPT Image
    my_prompt, _ = generate_enhanced_prompt(picked_subject, picked_style, "gemini")
    print(f"Enhanced Imagen prompt: {my_prompt}")

    current_time = int(time.time())
    current_time_string = str(current_time)
    image_path = f"/tmp/image_{BUSINESS_ACCOUNT_ID}_{current_time_string}.png"

    try:
        provider = generate_imagen_post_image(my_prompt, image_path)
    except Exception as e:
        print(f"Failed to generate image from all providers: {e}")
        return f"Error: No image generated ({e})", 500

    try:
        # Upload image to Google Cloud Storage
        print("Uploading image to Google Cloud Storage...")
        image_url = upload_to_bucket(current_time_string, image_path, "ai-bot-app-insta")
        print(f"Image uploaded to GCS: {image_url}")

        # Generate caption using vision model
        print("Generating caption...")
        ai_response = generate_caption(image_path, image_url, picked_subject)
        print(f"Generated caption: {ai_response}")

        caption = prompts.build_caption(ai_response, picked_style, provider)

        # Post to Instagram and Threads
        print("Posting to Instagram...")
        exec_instagram_post(image_url, caption)
        print("Posting to Threads...")
        post_to_threads_safely(image_url, caption)
    finally:
        # Clean up temporary image file
        print("Removing temporary image file...")
        remove_img_file(image_path)

    print("--- Finished Imagen Post to Instagram ---")
    return "ok", 200

MIN_CAROUSEL_IMAGES = 3


def generate_carousel_images(scene, styles, stamp):
    """
    Draw the same scene once per style, in parallel.

    Returns [(style, image_path), ...] in slide order, without the ones that failed.
    """
    def draw(number, style):
        image_path = f"/tmp/image_{BUSINESS_ACCOUNT_ID}_{stamp}_{number}.png"
        prompt, _ = generate_enhanced_prompt(scene, style, "gemini")
        print(f"Carousel image {number} prompt: {prompt}")
        try:
            generate_imagen_post_image(prompt, image_path)
            return style, image_path
        except Exception as e:  # noqa: BLE001 - the other slides can still be posted
            print(f"WARNING: carousel image {number} ({style}) failed: {e}")
            remove_img_file(image_path)
            return None

    with ThreadPoolExecutor(max_workers=len(styles)) as pool:
        results = list(pool.map(draw, range(1, len(styles) + 1), styles))
    return [result for result in results if result]


def build_story_collage(image_paths, story_path):
    """
    Put the slides on one 9:16 story, numbered like the carousel, with the vote question.

    Everything stays clear of the top and bottom areas that Instagram's buttons cover.
    """
    width, height, columns, gap = 1080, 1920, 2, 24
    tile_width, tile_height = 470, 588  # 4:5
    story = Image.new("RGB", (width, height), (18, 18, 24))
    draw = ImageDraw.Draw(story)
    draw.text((width // 2, 310), "Which one is your favorite?", fill="white",
              font=ImageFont.load_default(size=64), anchor="mm")
    number_font = ImageFont.load_default(size=52)
    for index, path in enumerate(image_paths):
        row, column = divmod(index, columns)
        in_row = min(columns, len(image_paths) - row * columns)  # a lone last image is centered
        left = (width - in_row * tile_width - (in_row - 1) * gap) // 2 + column * (tile_width + gap)
        top = 380 + row * (tile_height + gap)
        with Image.open(path) as image:
            story.paste(image.convert("RGB").resize((tile_width, tile_height)), (left, top))
        center = (left + 52, top + 52)
        draw.ellipse((center[0] - 38, center[1] - 38, center[0] + 38, center[1] + 38), fill=(18, 18, 24))
        draw.text(center, str(index + 1), fill="white", font=number_font, anchor="mm")
    story.save(story_path)


def post_carousel_story_safely(image_paths, stamp):
    """Post the collage story. The feed post is already public, so a failure is only logged."""
    story_path = f"/tmp/image_{BUSINESS_ACCOUNT_ID}_{stamp}_story.png"
    try:
        build_story_collage(image_paths, story_path)
        exec_instagram_story(upload_to_bucket(f"{stamp}_story", story_path, "ai-bot-app-insta"))
        return True
    except Exception as e:  # noqa: BLE001 - log and continue
        print(f"ERROR: Instagram story post failed (carousel is already published): {e}")
        return False
    finally:
        remove_img_file(story_path)


@app.route('/carousel_post_insta', methods=['GET'])
@require_job_token
def carousel_post_insta():
    """
    Post one scene in several art styles as a carousel on Instagram and
    Threads, plus one collage story.
    """
    print("--- Starting Carousel Post to Instagram ---")
    scene = invent_concept()
    styles = prompts.pick_carousel_styles()
    print(f"Picked scene: {scene}, Picked styles: {styles}")

    stamp = str(int(time.time()))
    slides = generate_carousel_images(scene, styles, stamp)
    try:
        if len(slides) < MIN_CAROUSEL_IMAGES:
            print(f"ERROR: only {len(slides)} carousel images were generated; nothing was posted")
            return "Error: not enough images generated", 500

        image_urls = [
            upload_to_bucket(f"{stamp}_{number}", path, "ai-bot-app-insta")
            for number, (_, path) in enumerate(slides, 1)
        ]
        text = generate_caption(slides[0][1], image_urls[0], scene,
                                request=prompts.carousel_caption_request(scene))
        caption = prompts.build_carousel_caption(text, [style for style, _ in slides])
        print(f"Carousel caption: {caption}")
        exec_instagram_carousel(image_urls, caption)
        post_carousel_story_safely([path for _, path in slides], stamp)
        post_to_threads_safely(image_urls, caption)
    finally:
        for _, path in slides:
            remove_img_file(path)

    print("--- Finished Carousel Post to Instagram ---")
    return "ok", 200


@app.route('/test_prompt_strategies', methods=['GET'])
@require_job_token
def test_prompt_strategies():
    """
    Test different prompt strategies and compare results.
    Useful for A/B testing and prompt optimization.
    """
    print("--- Testing Prompt Strategies ---")
    picked_subject = prompts.pick_subject()
    picked_style = prompts.pick_style()

    strategies = {
        'simple': f"{picked_subject}, {picked_style}",
        'enhanced': generate_enhanced_prompt(picked_subject, picked_style, "stability")[0],
        'sentence': generate_enhanced_prompt(picked_subject, picked_style, "openai")[0],
    }
    
    results = {}
    for strategy_name, prompt in strategies.items():
        print(f"\n--- Testing {strategy_name} strategy ---")
        print(f"Prompt: {prompt}")
        
        try:
            # Generate image with Stability AI Stable Image Core
            current_time = int(time.time())
            image_path = f"/tmp/test_{strategy_name}_{current_time}.png"
            negative_prompt = ""
            if strategy_name == 'enhanced':
                _, negative_prompt = generate_enhanced_prompt(picked_subject, picked_style, "stability")
            generate_stability_image(prompt, negative_prompt, image_path)
            results[strategy_name] = {"status": "success", "image_path": image_path}
            print(f"Saved test image to {image_path}")
            
        except Exception as e:
            print(f"Error testing {strategy_name}: {e}")
            results[strategy_name] = {"status": "error", "error": str(e)}
    
    print("--- Finished Testing Prompt Strategies ---")
    return {"strategies": strategies, "results": results}, 200

@app.route('/prompt_performance', methods=['GET'])
@require_job_token
def get_prompt_performance():
    """
    Get current prompt performance statistics.
    """
    return {"performance": prompt_performance}, 200

@app.route('/reset_prompt_performance', methods=['POST'])
@require_job_token
def reset_prompt_performance():
    """
    Reset prompt performance tracking.
    """
    global prompt_performance
    prompt_performance = {
        'stability': {'enhanced': 0, 'simple': 0},
        'dalle': {'enhanced': 0, 'simple': 0},
        'imagen': {'enhanced': 0, 'simple': 0}
    }
    return {"message": "Performance tracking reset"}, 200

# --- Utility Functions ---

def upload_to_bucket(blob_name, file_path, bucket_name):
    """
    Upload a file to Google Cloud Storage and return its public URL.
    """
    # Create a Cloud Storage client
    storage_client = storage.Client()

    # Get the bucket that the file will be uploaded to
    bucket = storage_client.bucket(bucket_name)

    # Create a new blob and upload the file's content
    blob = bucket.blob(blob_name)
    blob.upload_from_filename(file_path)

    # Make the blob publicly viewable
    blob.make_public()

    # Return the public URL of the uploaded file
    return blob.public_url

def exec_openai_vision(image_url, request):
    """
    Use OpenAI's vision model to answer a request (e.g. "write a caption") about an image.
    """
    print(f"Generating OpenAI vision description for image: {image_url}")
    response = openai.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": request,
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": image_url,
                    },
                },
            ],
            }
        ],
        max_tokens=1000,
    )

    ai_response = response.choices[0].message.content
    print(f"OpenAI vision response: {ai_response}")
    return ai_response

def gemini_chat_with_image(image_path, prompt_text):
    """
    Use Gemini API to generate a caption for an image given a prompt.
    """
    print(f"Generating Gemini caption for image: {image_path}")
    try:
        with open(image_path, "rb") as img_file:
            image_bytes = img_file.read()
        encoded_image = base64.b64encode(image_bytes)

        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_bytes(mime_type="image/png", data=base64.b64decode(encoded_image)),
                    types.Part.from_text(text=prompt_text)
                ],
            )
        ]

        generate_content_config = types.GenerateContentConfig(response_mime_type="text/plain")

        genai_client = get_genai_client()
        # Generate content with image and text
        response = ""
        for chunk in genai_client.models.generate_content_stream(
            model=GEMINI_CAPTION_MODEL,
            contents=contents,
            config=generate_content_config,
        ):
            response += chunk.text or ""
        print(f"Gemini response: {response}")

    except Exception as e:
        print(f"Error during image + text Gemini request: {e}")
        raise
    if not response.strip():
        raise RuntimeError("Gemini returned an empty caption")
    return response


def generate_caption(image_path, image_url, my_prompt, request=None):
    """
    Generate an SNS caption for the image.

    Tries Gemini first and falls back to OpenAI vision. If both fail, raises
    instead of returning error text, so an error message is never posted as
    an Instagram/Threads caption. `request` replaces the default instruction.
    """
    request = request or get_chat_with_image_template(my_prompt)
    try:
        return gemini_chat_with_image(image_path, request)
    except Exception as gemini_error:  # noqa: BLE001 - fall back to OpenAI
        print(f"WARNING: Gemini caption failed, falling back to OpenAI vision: {gemini_error}")
    caption = exec_openai_vision(image_url, request)
    if not caption or not caption.strip():
        raise RuntimeError("OpenAI vision returned an empty caption")
    return caption

def redact(params):
    """Copy of request params with the access token masked, for logging."""
    return {k: ("***" if k == "access_token" else v) for k, v in params.items()}


def post_to_threads_safely(image_url, caption):
    """Post to Threads, but never let a Threads failure fail the whole job.

    A list of image URLs is posted as a carousel.

    Instagram has already been published at this point, so returning an error
    would only make Cloud Scheduler report a failure (or retry and post twice).
    """
    try:
        if isinstance(image_url, list):
            exec_threads_carousel(image_url, caption)
        else:
            exec_threads_post(image_url, caption)
        return True
    except Exception as e:  # noqa: BLE001 - log and continue
        print(f"ERROR: Threads post failed (Instagram post is already published): {e}")
        return False


def wait_for_media_ready(media_id, access_token, timeout=120, poll_interval=2):
    """Waits for a media container to be ready for publishing."""
    print(f"Waiting for media container {media_id} to be ready...")
    start_time = time.time()
    while time.time() - start_time < timeout:
        status_url = f"https://graph.instagram.com/v22.0/{media_id}"
        status_params = {"fields": "status_code", "access_token": access_token}
        print("--- REQUEST ---")
        print(f"  Method: GET")
        print(f"  URL: {status_url} Params: {redact(status_params)}")
        response = requests.get(status_url, params=status_params)
        print("--- RESPONSE ---")
        print(f"  Status Code: {response.status_code}")
        print(f"  Text: {response.text}")
        if response.status_code != 200:
            print(f"Warning: Received status {response.status_code} when checking media status.")
            time.sleep(poll_interval)
            continue

        status_data = response.json()
        status = status_data.get("status_code")
        print(f"Current media status: {status}")

        if status == "FINISHED":
            print("Media is ready for publishing.")
            return True
        elif status == "ERROR" or status == "EXPIRED":
            raise Exception(f"Media container failed with status: {status}. Full response: {status_data}")

        time.sleep(poll_interval)

    raise Exception(f"Media container not ready after {timeout} seconds.")


def wait_for_threads_media_ready(media_id, access_token, timeout=120, poll_interval=2):
    """Waits for a Threads media container to be ready for publishing."""
    print(f"Waiting for Threads media container {media_id} to be ready...")
    start_time = time.time()
    while time.time() - start_time < timeout:
        status_url = f"https://graph.threads.net/v1.0/{media_id}"
        status_params = {"fields": "status", "access_token": access_token}
        print("--- REQUEST ---")
        print(f"  Method: GET")
        print(f"  URL: {status_url} Params: {redact(status_params)}")
        response = requests.get(status_url, params=status_params)
        print("--- RESPONSE ---")
        print(f"  Status Code: {response.status_code}")
        print(f"  Text: {response.text}")
        if response.status_code != 200:
            print(f"Warning: Received status {response.status_code} when checking Threads media status.")
            time.sleep(poll_interval)
            continue

        status_data = response.json()
        status = status_data.get("status")
        print(f"Current Threads media status: {status}")

        if status == "FINISHED":
            print("Threads media is ready for publishing.")
            return True
        elif status == "ERROR":
            raise Exception(f"Threads media container failed with status: {status}. Full response: {status_data}")

        time.sleep(poll_interval)

    raise Exception(f"Threads media container not ready after {timeout} seconds.")


def exec_instagram_post(image_url, caption):
    """
    Post an image and caption to Instagram (feed and story).
    """
    print("Executing Instagram post...")
    # Upload the image to Facebook
    url = f"https://graph.instagram.com/v22.0/{BUSINESS_ACCOUNT_ID}/media"
    # Every image is AI-generated. Since 2026-12-02 Instagram does not recommend
    # realistic AI content without the AI label, and the API can only set the
    # label when the container is created.
    params = {'access_token': PAGE_ACCESS_TOKEN, 'image_url':image_url, 'caption':caption, 'is_ai_generated': 'true'}
    print("--- REQUEST ---")
    print(f"  Method: POST")
    print(f"  URL: {url}")
    print(f"  Params: {redact(params)}")
    response = requests.post(url, params=params)
    print("--- RESPONSE ---")
    print(f"  Status Code: {response.status_code}")
    print(f"  Text: {response.text}")
    if response.status_code != 200:
        print(f"Failed to upload image for post: {response.text}")
        raise Exception(f"Failed to upload image: {response.text}")
    media_id = response.json()['id']
    print(f"Created media container for post with ID: {media_id}")

    # Wait for the media container to be ready
    wait_for_media_ready(media_id, PAGE_ACCESS_TOKEN)

    # Publish the photo to Instagram
    print(f"Publishing post with creation ID: {media_id}")
    url = f"https://graph.instagram.com/v22.0/{BUSINESS_ACCOUNT_ID}/media_publish"
    params = {'access_token': PAGE_ACCESS_TOKEN, 'creation_id': media_id}
    print("--- REQUEST ---")
    print(f"  Method: POST")
    print(f"  URL: {url}")
    print(f"  Params: {redact(params)}")
    response = requests.post(url, params=params)
    print("--- RESPONSE ---")
    print(f"  Status Code: {response.status_code}")
    print(f"  Text: {response.text}")
    if response.status_code != 200:
        print(f"Failed to publish photo for post: {response.text}")
        raise Exception(f"Failed to publish photo: {response.text}")

    print('instagram feed post published successfully!')

    # The feed post is already public. A story failure must not fail the job,
    # or Cloud Scheduler would retry and publish the feed post twice.
    try:
        exec_instagram_story(image_url)
    except Exception as e:  # noqa: BLE001 - log and continue
        print(f"ERROR: Instagram story post failed (feed post is already published): {e}")


def _instagram_post_request(endpoint, params):
    """POST to the Instagram API and return the new ID. Raises on any error response."""
    url = f"https://graph.instagram.com/v22.0/{BUSINESS_ACCOUNT_ID}/{endpoint}"
    params = {'access_token': PAGE_ACCESS_TOKEN, **params}
    print(f"POST {url} Params: {redact(params)}")
    response = requests.post(url, params=params)
    print(f"  Status Code: {response.status_code}  Text: {response.text}")
    if response.status_code != 200:
        raise Exception(f"Instagram {endpoint} request failed: {response.text}")
    return response.json()['id']


def exec_instagram_carousel(image_urls, caption):
    """
    Publish several images as one Instagram carousel post.

    Nothing is public until the last call, so a failure before it posts nothing.
    """
    children = []
    for image_url in image_urls:
        child_id = _instagram_post_request("media", {'image_url': image_url, 'is_carousel_item': 'true'})
        wait_for_media_ready(child_id, PAGE_ACCESS_TOKEN)
        children.append(child_id)

    # Meta's docs: for carousels, set the AI label on the carousel container only.
    carousel_id = _instagram_post_request("media", {
        'media_type': 'CAROUSEL', 'children': ",".join(children),
        'caption': caption, 'is_ai_generated': 'true',
    })
    wait_for_media_ready(carousel_id, PAGE_ACCESS_TOKEN)
    _instagram_post_request("media_publish", {'creation_id': carousel_id})
    print("instagram carousel published successfully!")


def exec_instagram_story(image_url):
    """
    Post an image to Instagram as a story.
    """
    # Upload the image to Facebook as story
    print("Uploading image for story...")
    url = f"https://graph.instagram.com/v22.0/{BUSINESS_ACCOUNT_ID}/media"
    params = {'access_token': PAGE_ACCESS_TOKEN, 'image_url':image_url, 'media_type':'STORIES', 'is_ai_generated': 'true'}
    print("--- REQUEST ---")
    print(f"  Method: POST")
    print(f"  URL: {url}")
    print(f"  Params: {redact(params)}")
    response = requests.post(url, params=params)
    print("--- RESPONSE ---")
    print(f"  Status Code: {response.status_code}")
    print(f"  Text: {response.text}")
    if response.status_code == 400:
        # Meta's docs do not say whether stories accept the AI label. Nothing is
        # published yet at this point, so retrying without it is safe.
        print("Story container was rejected; retrying without the AI label.")
        params.pop('is_ai_generated')
        response = requests.post(url, params=params)
        print(f"  Status Code: {response.status_code}")
        print(f"  Text: {response.text}")
    if response.status_code != 200:
        print(f"Failed to upload image for story: {response.text}")
        raise Exception(f"Failed to upload image: {response.text}")
    media_id = response.json()['id']
    print(f"Created media container for story with ID: {media_id}")

    # Wait for the media container to be ready
    wait_for_media_ready(media_id, PAGE_ACCESS_TOKEN)

    # Publish the photo to Instagram as story
    print(f"Publishing story with creation ID: {media_id}")
    url = f"https://graph.instagram.com/v22.0/{BUSINESS_ACCOUNT_ID}/media_publish"
    params = {'access_token': PAGE_ACCESS_TOKEN, 'creation_id': media_id}
    print("--- REQUEST ---")
    print(f"  Method: POST")
    print(f"  URL: {url}")
    print(f"  Params: {redact(params)}")
    response = requests.post(url, params=params)
    print("--- RESPONSE ---")
    print(f"  Status Code: {response.status_code}")
    print(f"  Text: {response.text}")
    if response.status_code != 200:
        print(f"Failed to publish photo for story: {response.text}")
        raise Exception(f"Failed to publish photo: {response.text}")
    
    print('instagram story published successfully!')

def exec_threads_post(image_url, text = ''):
    """
    Post an image and optional text to Threads in a single post.
    """
    print("Executing Threads post...")
    # Truncate text to 500 characters as required by Threads API
    if len(text) > 500:
        text = text[:500]
        print("Text truncated to 500 characters for Threads API.")

    # --- Step 1: Create media container for image and text ---
    print("--- REQUEST (Media Container) ---")
    url = f"https://graph.threads.net/v1.0/{THREADS_USER_ID}/threads"
    
    params = {
        'access_token': THREADS_API_TOKEN,
        'media_type': 'IMAGE',
        'image_url': image_url
    }
    if text:
        params['text'] = text

    print(f"  Method: POST, URL: {url}, Params: {redact(params)}")
    response = requests.post(url, params=params)
    print(f"--- RESPONSE ---\n  Status: {response.status_code}\n  Text: {response.text}")
    
    if response.status_code != 200:
        raise Exception(f"Failed to create media container on Threads: {response.text}")
    
    container_id = response.json()['id']
    print(f"Created media container with ID: {container_id}")

    # --- Step 2: Wait for media container to be ready ---
    if not wait_for_threads_media_ready(container_id, THREADS_API_TOKEN):
        raise Exception("Media container was not ready in time.")

    # --- Step 3: Publish the media container ---
    print("--- REQUEST (Publish Media) ---")
    url = f"https://graph.threads.net/v1.0/{THREADS_USER_ID}/threads_publish"
    params = {'access_token': THREADS_API_TOKEN, 'creation_id': container_id}
    
    print(f"  Method: POST, URL: {url}, Params: {redact(params)}")
    response = requests.post(url, params=params)
    print(f"--- RESPONSE ---\n  Status: {response.status_code}\n  Text: {response.text}")
    
    if response.status_code != 200:
        raise Exception(f"Failed to publish post to Threads: {response.text}")
        
    post_id = response.json()['id']
    print(f"Successfully published Threads post with ID: {post_id}")

def _threads_post_request(endpoint, params):
    """POST to the Threads API and return the new ID. Raises on any error response."""
    url = f"https://graph.threads.net/v1.0/{THREADS_USER_ID}/{endpoint}"
    params = {'access_token': THREADS_API_TOKEN, **params}
    print(f"POST {url} Params: {redact(params)}")
    response = requests.post(url, params=params)
    print(f"  Status Code: {response.status_code}  Text: {response.text}")
    if response.status_code != 200:
        raise Exception(f"Threads {endpoint} request failed: {response.text}")
    return response.json()['id']


def exec_threads_carousel(image_urls, text):
    """Publish several images as one Threads carousel. Nothing is public until the last call."""
    children = []
    for image_url in image_urls:
        child_id = _threads_post_request("threads", {
            'media_type': 'IMAGE', 'image_url': image_url, 'is_carousel_item': 'true',
        })
        wait_for_threads_media_ready(child_id, THREADS_API_TOKEN)
        children.append(child_id)
    carousel_id = _threads_post_request("threads", {
        'media_type': 'CAROUSEL', 'children': ",".join(children), 'text': text[:500],
    })
    wait_for_threads_media_ready(carousel_id, THREADS_API_TOKEN)
    _threads_post_request("threads_publish", {'creation_id': carousel_id})
    print("Threads carousel published successfully!")


def remove_img_file(image_path):
    """
    Remove a temporary image file from the filesystem.
    """
    if os.path.exists(image_path): # check if the file exists
        os.remove(image_path) # delete the file
        print(f"{image_path} has been deleted.")
    else:
        print(f"{image_path} does not exist.")
        
def get_chat_with_image_template(prompt):
    """
    Return the instruction for writing an Instagram caption for the image.
    """
    return prompts.caption_request(prompt)

if __name__ == '__main__':
    # Local run only (Cloud Run uses gunicorn). Debug mode is opt-in: FLASK_DEBUG=1
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
