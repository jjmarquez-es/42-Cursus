import os
import httpx
from dotenv import load_dotenv

load_dotenv()

TENANT_ID = os.getenv("TENANT_ID")
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")

TOKEN_URL = f"https://login.microsoftonline.com/{TENANT_ID}/oauth2/v2.0/token"

def test_connection():
    payload = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "scope": "https://graph.microsoft.com/.default",
        "grant_type": "client_credentials",
    }

    with httpx.Client() as client:
        response = client.post(TOKEN_URL, data=payload)

    if response.status_code == 200:
        data = response.json()
        print("✅ Conexión OAuth2 exitosa con el tenant.")
        print(f"Tipo de token: {data.get('token_type')}")
        print(f"Expira en: {data.get('expires_in')} segundos")
        print(f"Token (primeros 40 chars): {data.get('access_token')[:40]}...")
    else:
        print(f"❌ Error {response.status_code}:")
        print(response.text)

if __name__ == "__main__":
    test_connection()
