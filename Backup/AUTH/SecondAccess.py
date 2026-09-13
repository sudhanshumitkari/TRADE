# Import the required module from the fyers_apiv3 package
from fyers_apiv3 import fyersModel

# Define your Fyers API credentials
client_id = "ZMCYFKKGSD-100"  # Replace with your client ID
secret_key = "7KWJ6XLBQF"  # Replace with your secret key
redirect_uri = "https://www.google.com/"  # Replace with your redirect URI
response_type = "code" 
grant_type = "authorization_code"  

# The authorization code received from Fyers after the user grants access
auth_code = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJhcHBfaWQiOiJaTUNZRktLR1NEIiwidXVpZCI6IjM1NmU4MzUzYWY1NjQxNjdhMzg4MmRhZGI4NDQzM2YzIiwiaXBBZGRyIjoiIiwibm9uY2UiOiIiLCJzY29wZSI6IiIsImRpc3BsYXlfbmFtZSI6IllTNjMxMTgiLCJvbXMiOiJLMSIsImhzbV9rZXkiOiJiZDAwYWRmMmM1ZGQzMDc1YzNkNzM0ZmEyZTYwN2UxZmNjYzY5MWRjODEwYjMyMjc3ZWExNmMwMiIsImlzRGRwaUVuYWJsZWQiOiJOIiwiaXNNdGZFbmFibGVkIjoiTiIsImF1ZCI6IltcImQ6MVwiLFwiZDoyXCIsXCJ4OjBcIixcIng6MVwiLFwieDoyXCJdIiwiZXhwIjoxNzc5ODA2MDczLCJpYXQiOjE3Nzk3NzYwNzMsImlzcyI6ImFwaS5sb2dpbi5meWVycy5pbiIsIm5iZiI6MTc3OTc3NjA3Mywic3ViIjoiYXV0aF9jb2RlIn0.6VSItic-7J8AebpC1e5fTzuhxHKqkFdjluucbHZ6VnI"
# Create a session object to handle the Fyers API authentication and token generation
session = fyersModel.SessionModel(
    client_id=client_id,
    secret_key=secret_key, 
    redirect_uri=redirect_uri, 
    response_type=response_type, 
    grant_type=grant_type
)

# Set the authorization code in the session object
session.set_token(auth_code)

# Generate the access token using the authorization code
response = session.generate_token()

# Print the response, which should contain the access token and other details
print(response)

