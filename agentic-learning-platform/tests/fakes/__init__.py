"""Offline substitutes for component boundaries."""

def envelope(request):
    return dict(request_id=request.request_id, action=request.action, references=request.references)
