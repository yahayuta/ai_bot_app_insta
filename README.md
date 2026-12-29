# AI Social Media Bot

A Python-based bot that uses Generative AI to create and post content to Instagram and Threads. It integrates with Stability AI, OpenAI GPT Image (gpt-image-2), and Google Gemini (Gemini 3.1 Flash Image) for image generation and uses Google Gemini for intelligent caption creation.

## 🚀 Core Features

- **Multi-Provider Image Generation**: Creates images using Stability AI, OpenAI GPT Image (gpt-image-2), and Google Gemini (Gemini 3.1 Flash Image).
- **Automated Posting**: Publishes generated content to Instagram (feed and stories) and Threads.
- **Intelligent Captioning**: Leverages the Gemini vision model to generate relevant captions for your images.
- **Original Subjects Only**: `prompts.py` builds surreal, original scenes (no existing characters, real people or brands) and pairs them with a random art style, lighting, composition and mood in one coherent prompt.
- **Portrait Images**: Images are generated or cropped to 4:5, the tallest ratio Instagram feed posts accept.
- **Discovery-Oriented Captions**: Captions are a short hook, one sentence and a question, followed by at most 5 hashtags (Instagram's limit): what is in the picture, the art style and `#aiart`.
- **Style Carousels**: `/carousel_post_insta` draws one scene in 4 contrasting art styles and asks followers to vote.
- **Cloud Storage Integration**: Automatically uploads and serves images from Google Cloud Storage.
- **A/B Testing Framework**: Includes endpoints to test and compare different prompt strategies.

## 🔧 Setup and Configuration

### 1. Prerequisites
- Python 3.8+
- [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) installed and authenticated.
- A Google Cloud project with the Cloud Storage API enabled.

### 2. Installation
Clone the repository and install the required Python packages:
```bash
git clone https://github.com/your-username/ai_bot_app_insta.git
cd ai_bot_app_insta
pip install -r requirements.txt
```

### 3. Environment Variables
Create a `.env` file in the project root or set the following environment variables.

#### **API Credentials**
```bash
# Instagram & Threads Configuration
INSTA_PAGE_ACCESS_TOKEN="your_instagram_page_access_token"
INSTA_PAGE_VERIFY_TOKEN="your_webhook_verification_token"
INSTA_BUSINESS_ACCOUNT_ID="your_instagram_business_account_id"
THREADS_API_TOKEN="your_threads_api_token"
THREADS_USER_ID="your_threads_user_id"

# AI Provider Keys
OPENAI_TOKEN="your_openai_api_key"
STABILITY_KEY="your_stability_ai_key"
GEMINI_API_KEY="your_google_gemini_key"   # AI Studio (prepaid credits); not needed with Vertex AI

# Gemini via Vertex AI (billed to the Google Cloud project; the Cloud Run service account
# needs roles/aiplatform.user and the Vertex AI API must be enabled)
GOOGLE_GENAI_USE_VERTEXAI=true
GOOGLE_CLOUD_PROJECT="your_project_id"
GOOGLE_CLOUD_LOCATION="global"

# Endpoint protection (optional): once set, callers must send X-Job-Token with this value
JOB_TOKEN="a_long_random_string"
```

#### **Prompt Tuning (Optional)**
```bash
# Enable/disable advanced prompt features
ENABLE_ENHANCED_PROMPTS=true
ENABLE_NEGATIVE_PROMPTS=true
PROMPT_COMPLEXITY_LEVEL=2  # 1=simple, 2=enhanced, 3=complex
```

## ⚙️ Usage

### Local Development
To run the Flask server locally for development and testing:
```bash
flask run
```
The application will be available at `http://127.0.0.1:5000`.

### API Endpoints

#### **Content Generation**
Trigger a post using one of the following endpoints. Each endpoint generates an image with a different AI provider, creates a caption, and posts to Instagram and Threads.

- **Stability AI**: `GET /stability_post_insta`
- **OpenAI GPT Image (gpt-image-2)**: `GET /openai_post_insta`
- **Google Gemini (Gemini 3.1 Flash Image)**: `GET /imagen_post_insta`
- **Style carousel (4 images; carousel on Instagram and Threads, plus one numbered collage story)**: `GET /carousel_post_insta`. Give its scheduler job a long attempt deadline (e.g. 10 minutes) and no retries, so a slow run is never posted twice.

When `JOB_TOKEN` is set, every endpoint requires the header `X-Job-Token: <JOB_TOKEN>` and other requests get 403. While it is not set, requests are allowed and a warning is logged.

**Example:**
```bash
curl -H "X-Job-Token: $JOB_TOKEN" http://127.0.0.1:5000/stability_post_insta
```

#### **Testing & Analytics**
- `GET /test_prompt_strategies`: A/B test different prompt generation strategies.
- `GET /prompt_performance`: View performance statistics for prompts.
- `POST /reset_prompt_performance`: Reset the performance tracker.

## 🚀 Deployment

This application is designed to be deployed as a serverless container, for example, using Google Cloud Run.

To deploy to Google Cloud Run:
```sh
gcloud run deploy ai-bot-app-insta --source . --allow-unauthenticated --region=asia-northeast1 --project=yahayuta
```

### Setting Environment Variables in Cloud Run

After deploying the service, you need to set the environment variables in the Cloud Run console.

1.  Go to the [Google Cloud Console](https://console.cloud.google.com/).
2.  Navigate to the Cloud Run section.
3.  Select your service (`ai-bot-app-insta`).
4.  Click on **"Edit & Deploy New Revision"**.
5.  Under the **"Variables & Secrets"** tab, add the environment variables listed in the `.env` section.
6.  Click **"Deploy"**.

### Cloud Scheduler

After setting `JOB_TOKEN`, each scheduled job must send the token. In the job's settings, add the HTTP header `X-Job-Token` with the same value as `JOB_TOKEN`, or with gcloud:

```sh
gcloud scheduler jobs update http <job-name> --location=us-central1 --update-headers=X-Job-Token=<JOB_TOKEN>
```

### Tests

```bash
pip install -r requirements.txt pytest
pytest -q
```

## 📄 License

This project is open source. Feel free to modify and adapt it for your needs.
