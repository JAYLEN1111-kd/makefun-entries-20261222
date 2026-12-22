# read22 telepathic reply emotional closure inbox ghost
import os
TEXT = (
    "Sorry, I read it, composed the perfect reply in my head, enjoyed the "
    "emotional closure, then proudly moved on before remembering my phone is not "
    "telepathic and you never received any of it."
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
