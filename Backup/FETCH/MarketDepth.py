from fyers_apiv3 import fyersModel
from dotenv import load_dotenv
import os

base_dir = os.path.dirname(os.path.dirname(__file__))
env_path = os.path.join(base_dir, "config", ".env")
load_dotenv(env_path)


client_id = os.getenv("client_id")
access_token = os.getenv("access_token")

# Initialize the FyersModel instance with your client_id, access_token, and enable async mode
fyers = fyersModel.FyersModel(client_id=client_id, token=access_token,is_async=False, log_path="")

data = {
    "symbol":"NSE:SBIN-EQ",
    "ohlcv_flag":"1"
}

response = fyers.depth(data=data)
print(response)

