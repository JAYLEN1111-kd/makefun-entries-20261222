# egg22 soy-lace crisp edges jammy yolk sunrise skillet
import os
TEXT = (
    "Fry one egg, splash soy around its edges, and let the whites "
    "sizzle into salty caramel lace, yolk still molten-gold; "
    "slide onto hot toast and let the yolk be the sauce."
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
