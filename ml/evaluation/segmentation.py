"""Score a label raster against a held-out reference raster."""
import numpy as np


def score(predictions, reference, labels, pixel_area_km2):
    valid = (reference != 255) & (predictions != 255)
    n = len(labels)
    confusion = np.bincount(reference[valid].astype("int32") * n + predictions[valid],
                            minlength=n*n).reshape(n, n)
    truth, guesses, tp = confusion.sum(1), confusion.sum(0), confusion.diagonal()
    union = truth+guesses-tp
    present = truth>0
    rows = {label: {"iou": float(tp[i]/union[i]) if union[i] else None,
                    "dice": float(2*tp[i]/(truth[i]+guesses[i])) if truth[i]+guesses[i] else None,
                    "support": int(truth[i]), "area_error_km2": float((int(guesses[i])-int(truth[i]))*pixel_area_km2)}
            for i,label in enumerate(labels)}
    return {"accuracy":float(tp.sum()/max(1, confusion.sum())),
            "mean_iou":float(np.mean(tp[present] / union[present])) if present.any() else None,
            "mean_dice":float(np.mean(2*tp[present] / (truth[present]+guesses[present]))) if present.any() else None,
            "class_metrics": rows, "confusion": confusion.tolist(), "valid_pixels": int(valid.sum())}
