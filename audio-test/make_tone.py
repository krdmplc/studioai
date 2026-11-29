import math, struct, wave
with wave.open("tone.wav", "w") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
    w.writeframes(b"".join(struct.pack("<h", int(12000*math.sin(2*math.pi*440*i/44100))) for i in range(44100*5)))