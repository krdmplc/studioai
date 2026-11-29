import base64, os, sys
from openai import OpenAI

path = sys.argv[1]
fmt = path.rsplit(".", 1)[-1].lower()          # "mp3" or "wav"
audio = base64.b64encode(open(path, "rb").read()).decode()
client = OpenAI(base_url="https://api.opper.ai/v3/compat", api_key=os.environ["OPPER_API_KEY"])
question = sys.argv[2] if len(sys.argv) > 2 else "Describe everything you hear in this clip. If there is no music, say so. If you are unsure about anything, say unsure."

for model in ["mimo-v2.6-flash", "nemotron-3-nano-omni"]:
    try:
        r = client.chat.completions.create(model=model, max_tokens=2000, messages=[{"role": "user", "content": [
            {"type": "input_audio", "input_audio": {"data": audio, "format": fmt}},
            {"type": "text", "text": question}]}])
        c = r.choices[0]
        print(f"\n{model}: finish={c.finish_reason} prompt_tokens={r.usage.prompt_tokens}")
        print("content:", c.message.content)
        print("extra fields:", c.message.model_extra)   # reasoning text shows up here, if any
    except Exception as e:
        print(f"\n{model}: ERROR {e}")