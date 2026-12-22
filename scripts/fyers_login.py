import os
import webbrowser
from pathlib import Path

from dotenv import load_dotenv, set_key
from fyers_apiv3 import fyersModel

BASE_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BASE_DIR / ".env"

load_dotenv(ENV_FILE, override=True)

APP_ID = os.getenv("FYERS_APP_ID")
APP_SECRET = os.getenv("FYERS_APP_SECRET")
REDIRECT_URI = os.getenv("FYERS_REDIRECT_URI")

if not all([APP_ID, APP_SECRET, REDIRECT_URI]):
    raise SystemExit(
        "Missing FYERS_APP_ID, FYERS_APP_SECRET or FYERS_REDIRECT_URI in .env"
    )

session = fyersModel.SessionModel(
    client_id=APP_ID,
    secret_key=APP_SECRET,
    redirect_uri=REDIRECT_URI,
    response_type="code",
    grant_type="authorization_code",
    state="bharattrade_login",
)

# Generate the authorization URL.
auth_url = session.generate_authcode()

print("\nOpening FYERS login in your browser...")
webbrowser.open(auth_url)

print("\n1. Log in to FYERS.")
print("2. Complete the required authentication/2FA.")
print("3. Approve the BharatTrade AI application.")
print("4. After redirection, copy ONLY the auth_code query parameter.")

auth_code = input("\nPaste your authorization code here: ").strip()

if not auth_code:
    raise SystemExit("Authorization code cannot be empty.")

# Exchange authorization code for access token.
session.set_token(auth_code)
response = session.generate_token()

if not isinstance(response, dict) or response.get("s") != "ok":
    message = response.get("message", "Unknown authentication error")
    raise SystemExit(f"FYERS authentication failed: {message}")

access_token = response.get("access_token")

if not access_token:
    raise SystemExit("FYERS did not return an access token.")

# Store token locally without printing it.
set_key(str(ENV_FILE), "FYERS_ACCESS_TOKEN", access_token)

print("\nSUCCESS: FYERS access token generated.")
print("Token saved in your local .env file.")
print("The token itself has not been displayed.")
