# Import the required module from the fyers_apiv3 package
from fyers_apiv3 import fyersModel
from dotenv import load_dotenv
import os

base_dir = os.path.dirname(os.path.dirname(__file__))
env_path = os.path.join(base_dir, "config", ".env")
load_dotenv(env_path)

client_id = "ZMCYFKKGSD-100"  # Replace with your client ID
secret_key = "7KWJ6XLBQF"  # Replace with your secret key
redirect_uri = "https://www.google.com/"  # Replace with your redirect URI
response_type = "code" 
grant_type = "authorization_code"  
state =  os.getenv("state")

# Create a session model with the provided credentials
session = fyersModel.SessionModel(
    client_id=client_id,
    secret_key=secret_key,
    redirect_uri=redirect_uri,
    response_type=response_type
)

# Generate the auth code using the session model
response = session.generate_authcode()
os.startfile(response)
# Print the auth code received in the response
print(response)


