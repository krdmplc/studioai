import os
from openai import OpenAI

client = OpenAI(base_url="https://api.opper.ai/v3/compat", api_key=os.environ["OPPER_API_KEY"])

r = client.chat.completions.create(model="nemotron-3-nano-omni",
    messages=[{"role": "user", "content": "Say hello"}])
print(r)