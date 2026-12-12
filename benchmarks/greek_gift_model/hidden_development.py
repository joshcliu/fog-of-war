"""White's opening decision, using only its actual previous move and private views."""
def trigger(side, decision, previous, views):
    return side=="w" and decision==2 and previous=="d2d4" and len(views)==2 and views[0]==views[1]
