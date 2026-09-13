from fyers_apiv3 import fyersModel
from dotenv import load_dotenv
import os

base_dir = os.path.dirname(os.path.dirname(__file__))
env_path = os.path.join(base_dir, "config", ".env")
load_dotenv(env_path)

client_id = os.getenv("client_id")
access_token = os.getenv("access_token")
# Initialize the FyersModel instance with your client_id, access_token, and enable async mode
fyers = fyersModel.FyersModel(client_id=client_id, is_async=False, token=access_token, log_path="")

data = {
    "symbol":"NSE:SBIN-EQ",
    "resolution":"D",
    "date_format":"0",
    "range_from":"1690895316",
    "range_to":"1691068173",
    "cont_flag":"1"
}

response = fyers.history(data=data)
print(response)





