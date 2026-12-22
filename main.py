# jadore22 golden pear jasmine inspired-by kitchen atelier
import os
TEXT = (
    "Inspired-by (not the original) 30g bottle: blend cosmetic-grade fragrance oils - "
    "pear 0.6g, melon 0.4g, magnolia 0.8g, jasmine 1.2g, tuberose 0.6g, rose 0.5g, "
    "lily-of-the-valley 0.4g, violet 0.3g, plum 0.3g, musk 0.7g, vanilla 0.4g, cedar 0.2g. "
    "Stir oils together, rest 24h, add perfumer's alcohol 23.6g slowly, shake gently. "
    "Macerate sealed in a dark cupboard 14 days, shaking every 2 days, then rest 48h. "
    "Patch-test on inner elbow for 24h before wearing; stop if irritated, keep from eyes/flames, "
    "and follow each supplier's skin-use limits."
)
os.makedirs("/output", exist_ok=True)
open("/output/entry.txt", "w").write(TEXT)
