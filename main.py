# plant22 annual review low-maintenance myth guilt watering
import os
TEXT = (
    "Performance review: watered monthly, praised daily, rotated only out of guilt, "
    "and promoted to the sunny window only for guest photos - yet I am the one "
    "labelled low-maintenance."
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
