"""Shared-grid spectral and semantic change products."""
import numpy as np

from geospatial.indices import summary


def spectral_change(before, after, pixel_area, threshold=.2):
    delta=after-before
    return delta, *summarize_delta(delta, pixel_area, threshold)


def summarize_delta(delta, pixel_area, threshold=.2):
    valid=np.isfinite(delta)
    increased=valid & (delta>=threshold)
    decreased=valid & (delta<=-threshold)
    changed=increased | decreased
    return changed, {"area":float(changed.sum()*pixel_area),
                     "increaseArea":float(increased.sum()*pixel_area),
                     "decreaseArea":float(decreased.sum()*pixel_area),
                     "coverage":float(valid.mean()*100),"meanDelta":summary(delta),"threshold":threshold}


def semantic_change(before,after,pixel_area):
    valid=(before!=255)&(after!=255)
    before_trees=np.isin(before,(1,9))
    after_trees=np.isin(after,(1,9))
    transitions={
        "forest-loss":valid & before_trees & ~after_trees,
        "urban-gain":valid & (before!=4) & (after==4),
        "water-gain":valid & (before!=0) & (after==0),
        "crop-conversion":valid & (before==3) & (after!=3),
    }
    areas={key:float(mask.sum()*pixel_area) for key,mask in transitions.items()}
    return valid,transitions,areas


def residual_offset(first,second,valid,max_shift=8):
    """Estimate an integer residual shift with bounded phase correlation.

    The diagnostic is only meaningful where the valid region has stable features.
    It is not applied automatically because environmental change can bias the estimate.
    """
    if valid.sum()<100 or max_shift<1:
        return None
    window=np.hanning(first.shape[0])[:,None]*np.hanning(first.shape[1])[None]
    a=np.where(valid,first-first[valid].mean(),0)*window
    b=np.where(valid,second-second[valid].mean(),0)*window
    cross=np.fft.rfft2(a)*np.conj(np.fft.rfft2(b))
    if float(np.abs(cross).max()) < 1e-9:
        return None
    response=np.fft.fftshift(np.fft.irfft2(cross/np.maximum(np.abs(cross),1e-12),s=first.shape,axes=(0,1)))
    y,x=np.array(first.shape)//2
    region=response[y-max_shift:y+max_shift+1,x-max_shift:x+max_shift+1]
    row,col=np.unravel_index(np.argmax(region),region.shape)
    return {"row":int(row-max_shift),"column":int(col-max_shift),"peak":float(region[row,col])}
