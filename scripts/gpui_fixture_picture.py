"""Small fixed synthetic marker samples within a private process-owned receiver frame."""
def expected_pixel_boxes(rect, window):
    x,y,w,h=rect
    if w<32 or h<32 or x<0 or y<0 or x+w>window[0] or y+h>window[1]:
        raise ValueError('fixture frame outside owned window')
    draw=min(w,h*4/3);l=x+(w-draw)/2
    return [(round(l+draw*f)-3,y+h//2-3) for f in (.25,.75)]

def has_marker(raw, expected):
    return len(raw)==7*7*3 and sum(all(abs(raw[i+c]-expected[c])<=26 for c in range(3)) for i in range(0,len(raw),3))>=35
