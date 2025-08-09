import os
import base64
import requests
from dotenv import load_dotenv
from django.shortcuts import redirect, render
from django.http import JsonResponse
import google.generativeai as genai

# Load environment variables
load_dotenv()

# Spotify and Gemini config
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")
SPOTIFY_REDIRECT_URI = os.getenv("SPOTIFY_REDIRECT_URI")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Configure Gemini
genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel("gemini-2.0-flash")


# Home page where user inputs sentence
def home(request):
    return render(request, "home.html")  # Create home.html in templates folder


# Redirect user to Spotify auth page
def spotify_login(request):
    scope = "playlist-read-private"
    auth_url = (
        "https://accounts.spotify.com/authorize"
        f"?client_id={SPOTIFY_CLIENT_ID}"
        f"&response_type=code"
        f"&redirect_uri={SPOTIFY_REDIRECT_URI}"
        f"&scope={scope}"
    )
    return redirect(auth_url)


# Spotify callback URL to exchange code for token
def spotify_callback(request):
    code = request.GET.get("code")

    token_url = "https://accounts.spotify.com/api/token"
    auth_header = base64.b64encode(
        f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}".encode()
    ).decode("utf-8")

    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": SPOTIFY_REDIRECT_URI,
    }

    headers = {
        "Authorization": f"Basic {auth_header}",
        "Content-Type": "application/x-www-form-urlencoded",
    }

    response = requests.post(token_url, data=payload, headers=headers)
    token_info = response.json()

    access_token = token_info.get("access_token")

    if not access_token:
        return JsonResponse({"error": "Failed to get access token"}, status=400)

    request.session["spotify_token"] = access_token
    return redirect("home")  # Redirect back to input page


# Gemini + Spotify integrated endpoint
# Gemini + Spotify integrated endpoint
def detect_mood_and_get_playlist(request):
    if request.method == "POST":
        sentence = request.POST.get("sentence")
        access_token = request.session.get("spotify_token")

        if not access_token:
            return render(request, "error.html", {"message": "Not authenticated with Spotify."})

        # Step 1: Gemini Mood Detection with restricted vocabulary
        allowed_moods = ["happy", "sad", "angry", "relaxed", "romantic", "energetic", "calm", "excited"]
        prompt = (
            "You are a mood detection AI. Return only one word from this list:\n"
            "happy, sad, angry, relaxed, romantic, energetic, calm, excited.\n\n"
            f"Sentence: {sentence}\nMood:"
        )

        try:
            gemini_response = model.generate_content(prompt)
            mood = gemini_response.text.strip().lower()
            if mood not in allowed_moods:
                return render(request, "error.html", {"message": f"Unrecognized mood: {mood}"})
        except Exception as e:
            return render(request, "error.html", {"message": f"Gemini failed: {str(e)}"})

        # Step 2: Map detected mood to better Spotify search terms
        mood_to_query = {
            "happy": "feel good upbeat songs",
            "sad": "emotional chill sad songs",
            "angry": "hard rock metal anger release",
            "relaxed": "peaceful instrumental calm vibes",
            "romantic": "romantic love slow songs",
            "energetic": "high energy workout music",
            "calm": "ambient relaxation chill music",
            "excited": "party hits dance music"
        }

        search_query = mood_to_query.get(mood, mood)

        # Step 3: Spotify Search
        search_url = "https://api.spotify.com/v1/search"
        headers = {"Authorization": f"Bearer {access_token}"}
        params = {"q": search_query, "type": "playlist", "limit": 1}

        spotify_response = requests.get(search_url, headers=headers, params=params)

        if spotify_response.status_code != 200:
            return render(request, "error.html", {"message": "Spotify search failed"})

        data = spotify_response.json()
        try:
            playlist = data["playlists"]["items"][0]
            playlist_info = {
                "mood": mood,
                "playlist_name": playlist["name"],
                "playlist_url": playlist["external_urls"]["spotify"],
                "image": playlist["images"][0]["url"] if playlist["images"] else "",
            }
            return render(request, "result.html", playlist_info)
        except (IndexError, KeyError):
            return render(request, "error.html", {"message": "No playlist found for the detected mood."})

    return redirect("home")
